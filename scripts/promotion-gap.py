#!/usr/bin/env python3
"""What is on one environment and not yet on the next, for every repository of the product.

    python3 -I scripts/promotion-gap.py --config promotion-gap.config.json

Run it BEFORE a promotion: the output is the checklist of what must travel. Run it AFTER: the output shows
that nothing was left behind. It always reads every configured repository and environment and has no option to
narrow it, because the repository nobody named is the one that gets missed. It only reads.

Google Cloud Run only. Copy scripts/promotion-gap.config.example.json to start.

CONFIG (JSON; paths are relative to the config file; "_comment" keys are ignored)
  region          Cloud Run region
  environments    list of {name, project}, in promotion order; at least two
  exclude_paths   optional; paths that differ per environment on purpose and are no gap (deploy files, docs)
  commit_from     optional; where a running container names its commit:
                    "tag"          the image tag (default): a commit sha, or a git release tag. An image
                                   deployed by digest alone has its tags looked up in Artifact Registry
                    "label:<key>"  a label on the revision
                    "env:<NAME>"   an environment variable of the container
  repositories    list of
      name, path  the repository and its local clone
      remote      optional, default "origin"
      refs        {environment: branch name, or "deployed"}
                    a branch when that environment has its own branch;
                    "deployed" when one main line is promoted: compare with the commit each service runs
      services    list of {name, container?, paths?}
                    name       Cloud Run service; "{env}" is replaced by the environment name
                    container  needed only when a revision has more than one
                    paths      optional; the part of the repository the service is built from

EXIT CODES
  0  everything was read and there is no gap
  1  everything was read and there are gaps
  2  INCOMPLETE: something could not be read, or the config is wrong. This is never "no gap", even when no
     gap was seen in the part that could be read. It wins over 1.
"""
import argparse
import json
import os
import re
import subprocess
import sys

SHOWN = 20
SHA = re.compile(r"[0-9a-f]{7,40}")


class ConfigError(Exception):
    pass


class ReadError(Exception):
    pass


# ---- config --------------------------------------------------------------------------------------------------

def keys(obj, where, required, optional=()):
    if not isinstance(obj, dict):
        raise ConfigError(f"{where} must be an object")
    have = {k for k in obj if k != "_comment"}
    if missing := set(required) - have:
        raise ConfigError(f"{where} lacks {', '.join(sorted(missing))}")
    if unknown := have - set(required) - set(optional):
        raise ConfigError(f"{where} has unknown key(s) {', '.join(sorted(unknown))}")


def strings(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{where} must be a list of non-empty strings")
    return value


def no_placeholders(node, where="config"):
    if isinstance(node, dict):
        for k, v in node.items():
            if k != "_comment":
                no_placeholders(v, f"{where}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            no_placeholders(v, f"{where}[{i}]")
    elif isinstance(node, str) and (not node.strip() or re.search(r"<[^<>]*>", node)):
        raise ConfigError(f"{where} is not filled in: {node!r}")


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f"cannot read {path}: {e}") from e
    no_placeholders(cfg)
    keys(cfg, "config", ("region", "environments", "repositories"), ("exclude_paths", "commit_from"))
    cfg.setdefault("exclude_paths", [])
    strings(cfg["exclude_paths"], "exclude_paths")
    cfg.setdefault("commit_from", "tag")
    if not re.fullmatch(r"tag|label:.+|env:.+", str(cfg["commit_from"])):
        raise ConfigError('commit_from must be "tag", "label:<key>" or "env:<NAME>"')
    for part in ("environments", "repositories"):
        if not isinstance(cfg[part], list):
            raise ConfigError(f"{part} must be a list")
    for i, env in enumerate(cfg["environments"]):
        keys(env, f"environments[{i}]", ("name", "project"))
    names = [e["name"] for e in cfg["environments"]]
    if len(names) < 2 or len(set(names)) != len(names):
        raise ConfigError("environments needs at least two different names, in promotion order")
    if not cfg["repositories"]:
        raise ConfigError("repositories is empty: nothing would be checked")
    base = os.path.dirname(os.path.abspath(path))
    for i, repo in enumerate(cfg["repositories"]):
        where = f"repositories[{i}]"
        keys(repo, where, ("name", "path", "refs", "services"), ("remote",))
        repo.setdefault("remote", "origin")
        repo["path"] = os.path.normpath(os.path.join(base, repo["path"]))
        keys(repo["refs"], f"{where}.refs", names)
        if not isinstance(repo["services"], list):
            raise ConfigError(f"{where}.services must be a list")
        for j, svc in enumerate(repo["services"]):
            keys(svc, f"{where}.services[{j}]", ("name",), ("container", "paths"))
            if "paths" in svc and not strings(svc["paths"], f"{where}.services[{j}].paths"):
                raise ConfigError(f"{where}.services[{j}].paths is empty: nothing would be compared")
        if not repo["services"] and "deployed" in repo["refs"].values():
            raise ConfigError(f'{where} uses "deployed" but lists no service to read it from')
    repo_names = [r["name"] for r in cfg["repositories"]]
    if len(set(repo_names)) != len(repo_names):
        raise ConfigError("two repositories have the same name")
    return cfg


# ---- reading -------------------------------------------------------------------------------------------------

def run(cmd, what, timeout):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "CLOUDSDK_CORE_DISABLE_PROMPTS": "1"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ReadError(f"{what}: {e}") from e
    if r.returncode != 0:
        detail = (r.stderr.strip() or r.stdout.strip() or "no message").splitlines()[-1][:200]
        raise ReadError(f"{what}: exit {r.returncode}: {detail}")
    return r.stdout


def git(repo, *args):
    return run(["git", "-C", repo["path"], *args], f"git {args[0]}", 180)


def gcloud_json(project, region, *args):
    what = "gcloud " + " ".join(args)
    out = run(["gcloud", *args, f"--project={project}", f"--region={region}", "--format=json"], what, 90)
    try:
        data = json.loads(out)
    except ValueError as e:
        raise ReadError(f"{what}: the answer is not JSON") from e
    if not isinstance(data, dict) or not data:
        raise ReadError(f"{what}: empty answer")
    return data


def tags_of(image):
    """Every tag of an image that is deployed by digest alone, which is how a promoted image is deployed."""
    path, _, digest = image.partition("@")
    what = f"gcloud artifacts docker tags list {path}"
    out = run(["gcloud", "artifacts", "docker", "tags", "list", path, "--format=json"], what, 90)
    try:
        # name and version arrive as full resource names: .../tags/<tag>, .../versions/sha256:...
        return [t["tag"].rsplit("/", 1)[-1] for t in json.loads(out) if t["version"].rsplit("/", 1)[-1] == digest]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ReadError(f"{what}: the answer is not a list of tags") from e


def commit_of(repo, value):
    # A branch name such as `main` must not resolve: it would always look up to date.
    ref = value if SHA.fullmatch(value) else f"refs/tags/{value}"
    return git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}").strip()


def commit_from_tags(repo, name, image):
    found = set()
    tags = tags_of(image)
    for tag in tags:
        try:
            found.add(commit_of(repo, tag))
        except ReadError:
            pass  # `latest` and the like say nothing about a commit
    if len(found) != 1:
        raise ReadError(f"{name}: the running image has {len(tags)} tag(s), which name {len(found)} commits of "
                        f"{repo['name']}; expected exactly one")
    return found.pop()


def running_commit(repo, svc, env, cfg):
    """The commit of the revision that SERVES the traffic, not of the newest one."""
    name = svc["name"].replace("{env}", env["name"])
    service = gcloud_json(env["project"], cfg["region"], "run", "services", "describe", name)
    serving = {t.get("revisionName") for t in service.get("status", {}).get("traffic") or [] if t.get("percent")}
    if len(serving) != 1 or None in serving:
        raise ReadError(f"{name}: traffic goes to {len(serving)} revisions; expected exactly one")
    rev = gcloud_json(env["project"], cfg["region"], "run", "revisions", "describe", serving.pop())
    containers = rev.get("spec", {}).get("containers") or []
    if svc.get("container"):
        containers = [c for c in containers if c.get("name") == svc["container"]]
    if len(containers) != 1:
        raise ReadError(f'{name}: {len(containers)} matching containers; set "container" to the one that is meant')
    kind, _, key = cfg["commit_from"].partition(":")
    if kind == "tag":
        image = containers[0].get("image", "")
        value = image.split("@", 1)[0].rsplit("/", 1)[-1].partition(":")[2]
        if not value and "@" in image:
            return commit_from_tags(repo, name, image)
    elif kind == "label":
        value = (rev.get("metadata", {}).get("labels") or {}).get(key, "")
    else:
        value = next((e.get("value", "") for e in containers[0].get("env") or [] if e.get("name") == key), "")
    if not value:
        raise ReadError(f"{name}: the running revision names no commit (commit_from = {cfg['commit_from']})")
    try:
        return commit_of(repo, value)
    except ReadError as e:
        raise ReadError(f"{name}: {value!r} is not a commit or release tag in {repo['name']}") from e


# ---- comparing ----------------------------------------------------------------------------------------------

def pathspec(cfg, svc=None):
    # `top` anchors at the repository root. The root itself is written ":(top)": ":(top)." matches nothing, silently.
    paths = [os.path.normpath(p) for p in (svc or {}).get("paths") or ["."]]
    include = [":(top)" if p == "." else f":(top){p}" for p in paths]
    # a service built only from an excluded folder (a gateway under deploy/) must still be compared
    exclude = [p for p in cfg["exclude_paths"]
               if not any(o == os.path.normpath(p) or o.startswith(os.path.normpath(p) + "/") for o in paths)]
    return include + [f":(top,exclude){p}" for p in exclude]


def unknown_paths(repo, svc, commits):
    """A mistyped path matches nothing, and nothing looks exactly like "no gap"."""
    return [p for p in svc.get("paths") or [] if os.path.normpath(p) != "." and not
            any(git(repo, "ls-tree", "--name-only", c, "--", os.path.normpath(p)).strip() for c in commits)]


def differing(repo, old, new, spec):
    return [f for f in git(repo, "diff", "--name-only", "-z", old, new, "--", *spec).split("\0") if f]


def show(items, label):
    for item in items[:SHOWN]:
        print(f"      {label} {item}")
    if len(items) > SHOWN:
        print(f"      ... showing {SHOWN} of {len(items)}")


def describe(repo, shas):
    return [git(repo, "log", "-1", "--format=%h %ad %s", "--date=short", s).strip()[:150] for s in shas]


class Report:
    def __init__(self):
        self.gaps, self.unread, self.compared, self.services = 0, [], 0, 0

    def failed(self, where, error):
        self.unread.append(where)
        print(f"  NOT READ  {where}: {error}")


def compare(rep, repo, title, old, new, commits, cfg, svc=None):
    spec = pathspec(cfg, svc)
    commits, files = describe(repo, commits), differing(repo, old, new, spec)
    rep.compared += 1
    rep.gaps += len(commits) + len(files)
    print(f"  {'GAP' if commits or files else 'ok ':9} {title}: {len(commits)} commit(s), {len(files)} file(s)")
    show(commits, "commit")
    show(files, "file  ")


def check(repo, cfg, rep):
    name, envs = repo["name"], cfg["environments"]
    print(f"== {name}")
    try:
        if git(repo, "rev-parse", "--is-shallow-repository").strip() != "false":
            raise ReadError("shallow clone: its history is cut off, so commits would be missed")
        git(repo, "fetch", "--quiet", "--prune", repo["remote"])  # without --prune a branch deleted there is still read here
    except ReadError as e:
        rep.failed(name, e)
        return
    refs, running = {}, {}
    for env in envs:
        ref = repo["refs"][env["name"]]
        if ref != "deployed":
            try:
                refs[env["name"]] = git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options",
                                        f"refs/remotes/{repo['remote']}/{ref}^{{commit}}").strip()
            except ReadError:
                rep.failed(f"{name} {env['name']}", f"no branch {ref!r} on {repo['remote']}")
        for i, svc in enumerate(repo["services"]):
            label = svc["name"].replace("{env}", env["name"])
            try:
                running[env["name"], i] = running_commit(repo, svc, env, cfg)
                rep.services += 1
                print(f"  runs      {env['name']}: {label} at {running[env['name'], i][:12]}")
            except ReadError as e:
                rep.failed(f"{name} {env['name']} {label}", e)

    known = {*refs.values(), *running.values()}
    for svc in repo["services"]:
        for p in unknown_paths(repo, svc, known) if known else []:
            rep.failed(f"{name} {svc['name']}", f'path {p!r} exists in no environment; check "paths" in the config')

    # 1. each service runs what its environment's branch holds
    for env in envs:
        if env["name"] not in refs:
            continue
        for i, svc in enumerate(repo["services"]):
            old = running.get((env["name"], i))
            if old:
                try:
                    compare(rep, repo, f"{env['name']}: {svc['name'].replace('{env}', env['name'])} against its branch",
                            old, refs[env["name"]], [], cfg, svc)
                except ReadError as e:
                    rep.failed(f"{name} {env['name']} {svc['name']}", e)

    # 2. each environment holds what the one before it holds
    for src, dst in zip(envs, envs[1:]):
        s, d = src["name"], dst["name"]
        by_branch = "deployed" not in (repo["refs"][s], repo["refs"][d])
        for i, svc in [(None, None)] if by_branch else list(enumerate(repo["services"])):
            title = f"{s} -> {d}" + ("" if by_branch else f": {svc['name']}")
            new = refs.get(s) if repo["refs"][s] != "deployed" else running.get((s, i))
            old = refs.get(d) if repo["refs"][d] != "deployed" else running.get((d, i))
            if not new or not old:
                rep.failed(f"{name} {title}", "not compared, because a side could not be read")
                continue
            try:
                if by_branch:  # a cherry-picked commit has another sha, so compare by content
                    commits = [l[2:] for l in git(repo, "cherry", old, new).splitlines() if l.startswith("+")]
                else:
                    commits = git(repo, "rev-list", f"{old}..{new}", "--", *pathspec(cfg, svc)).split()
                compare(rep, repo, title, old, new, commits, cfg, svc)
            except ReadError as e:
                rep.failed(f"{name} {title}", e)


def main():
    ap = argparse.ArgumentParser(description="What is on one environment and not yet on the next.")
    ap.add_argument("--config", required=True)
    try:
        cfg = load(ap.parse_args().config)
    except ConfigError as e:
        print(f"RESULT: INCOMPLETE - nothing was checked. Config: {e}")
        return 2
    rep = Report()
    for repo in cfg["repositories"]:
        check(repo, cfg, rep)
    read = f"{len(cfg['repositories'])} repositories, {rep.services} running services, {rep.compared} comparisons"
    gaps = f"{rep.gaps} gap item(s); promote or explain each one"
    print()
    if rep.unread or not rep.compared:
        print(f"RESULT: INCOMPLETE - {len(rep.unread)} item(s) not read, so this says nothing about them ({read}). "
              + (gaps if rep.gaps else "No gap in the part that was read."))
        return 2
    print(f"RESULT: {'GAPS - ' + gaps if rep.gaps else 'NO GAPS'} ({read})")
    return 1 if rep.gaps else 0


if __name__ == "__main__":
    sys.exit(main())
