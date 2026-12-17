#!/usr/bin/env python3
"""KURDWAY local routing engine setup and private preview integration.
Explicitly run engine-install to download public routing data; no GPS leaves the server.
"""
import argparse, os, sys, subprocess, shutil, math, hashlib, tempfile, json, re
from pathlib import Path
from routing_channel import LEGACY_PORT, policy, identity, require, require_clear_port
from governance.quality_gate import MIB
ROOT=Path(__file__).resolve().parent
from routing_runtime import BASE, IMAGE, operation
BOXES=((34.5,42,37.5,46.5),(33,44.5,38.5,48.5),(36.5,38,40.5,45),(35.5,36,37.5,42.5))
def tiles():
    return sorted({f"E{x}_N{y}.rd5" for s,w,n,e in BOXES for x in range(math.floor(w/5)*5,math.floor(e/5)*5+1,5) for y in range(math.floor(s/5)*5,math.floor(n/5)*5+1,5)})
def install_engine():
    """Explicit, approved missing-segment recovery only. Never replace originals."""
    import httpx
    conf = policy()
    identity(conf, "worker_uid")
    folder = BASE / "segments4"
    if folder.resolve() != folder or set(conf["segments"]) != set(tiles()):
        raise SystemExit("Unsafe segment directory or manifest")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    total = 0
    for name in tiles():
        dest = folder / name
        if dest.is_symlink():
            raise SystemExit("Unsafe segment path")
        if dest.exists():
            continue
        with tempfile.NamedTemporaryFile(dir=folder) as output:
            digest = hashlib.sha256()
            with httpx.stream("GET", "https://brouter.de/brouter/segments4/"+name,
                              trust_env=False, follow_redirects=False, timeout=90) as response:
                response.raise_for_status()
                for chunk in response.iter_raw(chunk_size=MIB):
                    total += len(chunk)
                    if total > 480*MIB or shutil.disk_usage(folder).free < 2304*MIB:
                        raise SystemExit("Segment budget exceeded")
                    digest.update(chunk)
                    output.write(chunk)
            output.flush()
            if digest.hexdigest() != conf["segments"][name]:
                raise SystemExit("Unapproved segment")
            os.link(output.name, dest)
    print("Segment recovery finished. The pinned image must already be cached.")


def build():
    """The preview is checked in. Never regenerate the old anonymous POST gate."""
    if subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip()!="feature/v54-hiking-ui":
        raise SystemExit("Wrong branch")
    subprocess.run([sys.executable,"-m","pytest","-q"],cwd=ROOT,check=True)
    subprocess.run(["git","diff","--check"],cwd=ROOT,check=True)

def verify_retirement(container, ports):
    """The retained engine must be stopped even if no listener is visible."""
    require(container == ["/kurdway-brouter", IMAGE, "exited", "no", False])
    require(type(container[-1]) is bool)
    require(isinstance(ports, list))
    for entry in ports:
        require(isinstance(entry, dict))
        port = entry.get("sourcePort")
        require(type(port) is int and 0 < port <= 65535 and port != LEGACY_PORT)


def retirement_check():
    """Operator-only Codespaces audit. Never called by the API or worker."""
    name = os.environ.get("CODESPACE_NAME", "")
    require(re.fullmatch(r"[a-z0-9-]{1,128}", name))
    template = "[" + ",".join("{{json ." + field + "}}" for field in
        ("Name", "Config.Image", "State.Status", "HostConfig.RestartPolicy.Name",
         "HostConfig.AutoRemove")) + "]"

    def read(command):
        output = subprocess.check_output(command, timeout=30, stderr=subprocess.DEVNULL,
                                         stdin=subprocess.DEVNULL)
        return json.loads(output)

    container = read(["/usr/bin/docker", "--host=unix:///var/run/docker.sock",
                      "inspect", "--type=container", "--format", template, "kurdway-brouter"])
    ports = read(["/usr/bin/gh", "codespace", "ports", "-c", name, "--json", "sourcePort"])
    require_clear_port()
    verify_retirement(container, ports)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["build","tiles","engine-install","engine-start","probe","start","auto","api-check","retirement-check","preflight","status","stop"],default="build",nargs="?")
    a=parser.parse_args().action
    if a=="tiles":print("\n".join(tiles()))
    elif a=="retirement-check":
        try:
            retirement_check()
        except (OSError, ValueError, subprocess.SubprocessError):
            raise SystemExit("Retirement incomplete or unverified. Check Docker, host sockets and Codespaces Ports.") from None
        print("Legacy engine exited, restart off, port 17777 clear and unforwarded.")
    elif a=="engine-install":install_engine()
    elif a=="build":build()
    else:operation(a)
if __name__=="__main__":main()
