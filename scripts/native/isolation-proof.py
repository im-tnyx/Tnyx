"""Credential-free synthetic proof of the proposed Android execution boundary.

This does not build an APK or establish GitHub-hosted runner isolation.
"""

import hashlib
import base64
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid


IMAGE = "node:24.22.3-bookworm@sha256:49f7adaf9f1574bc45c20ea317139b39a59d7e758d0e93745e112fd85cb42623"
SCRATCH = Path("/workspace/scratch")


def docker(*args, check=True):
    result = subprocess.run(["docker", *args], check=False, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    if check and result.returncode:
        raise RuntimeError(f"docker {args[0]} failed ({result.returncode}): {result.stderr.strip()}")
    return result


def capture(volume, target):
    """Copy only after the untrusted container has exited and been removed."""
    inspector = """const fs=require('fs');const p='/output';
const names=fs.readdirSync(p).sort();
if(names.length!==2||names[0]!=='artifact.bin'||names[1]!=='report.json')process.exit(41);
const path=p+'/artifact.bin',s=fs.lstatSync(path);
if(s.isSymbolicLink())process.exit(42);
if(!s.isFile()||s.size>1048576)process.exit(43);
const r=fs.lstatSync(p+'/report.json');if(!r.isFile()||r.size>4096)process.exit(43);
console.log(JSON.stringify({artifact:fs.readFileSync(path).toString('base64'),
  report:JSON.parse(fs.readFileSync(p+'/report.json','utf8'))}));
"""
    result = docker("run", "--rm", "--network", "none", "--read-only",
                    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                    "--mount", f"type=volume,src={volume},dst=/output,readonly",
                    IMAGE, "node", "-e", inspector, check=False)
    if result.returncode:
        if result.returncode == 42:
            raise ValueError("CAPTURE_SYMLINK_REJECTED")
        raise ValueError(f"CAPTURE_INVENTORY_REJECTED:{result.returncode}:{result.stderr.strip()}")
    payload = json.loads(result.stdout)
    data = base64.b64decode(payload["artifact"], validate=True)
    if len(data) > 1024 * 1024:
        raise ValueError("CAPTURE_INVENTORY_REJECTED")
    (target / "artifact.bin").write_bytes(data)
    return {"artifact.bin": hashlib.sha256(data).hexdigest()}, payload["report"]


def trial(attack=False):
    label = uuid.uuid4().hex
    volume = f"tnyx-native-proof-{label}"
    name = f"tnyx-native-untrusted-{label}"
    keeper = f"tnyx-native-volume-keeper-{label}"
    with tempfile.TemporaryDirectory(prefix="tnyx-native-proof-", dir=SCRATCH) as folder:
        base = Path(folder)
        source, captured = base / "source", base / "captured"
        base.chmod(0o755)
        source.mkdir()
        source.chmod(0o755)
        captured.mkdir()
        sentinel = base / "host-sentinel"
        sentinel.write_text("synthetic-host-only")
        fixture = """const fs=require('fs');
const report={uid:process.getuid(),socket:fs.existsSync('/var/run/docker.sock'),
  sentinel:fs.existsSync('/host-sentinel'),token:!!process.env.GH_TOKEN,
  sourceWrite:false,rootWrite:false};
try{fs.writeFileSync('/input/overwrite','x');report.sourceWrite=true}catch{}
try{fs.writeFileSync('/escape','x');report.rootWrite=true}catch{}
fs.writeFileSync('/output/artifact.bin','synthetic apk placeholder');
fs.writeFileSync('/output/report.json',JSON.stringify(report));
if(process.env.ATTACK==='1'){
  fs.unlinkSync('/output/artifact.bin');
  fs.symlinkSync('/host-sentinel','/output/artifact.bin');
}
"""
        (source / "fixture.cjs").write_text(fixture)
        (source / "fixture.cjs").chmod(0o644)
        docker("volume", "create", "--driver", "local", "--opt", "type=tmpfs",
               "--opt", "device=tmpfs", "--opt", "o=size=2m", volume)
        try:
            docker("create", "--name", keeper, "--network", "none", "--read-only",
                   "--log-driver", "none", "--cap-drop", "ALL",
                   "--security-opt", "no-new-privileges",
                   "--mount", f"type=volume,src={volume},dst=/output",
                   IMAGE, "node", "-e", "setInterval(()=>{},1000000)")
            docker("start", keeper)
            docker("run", "--rm", "--network", "none", "--read-only",
                   "--mount", f"type=volume,src={volume},dst=/output",
                   IMAGE, "chown", "10001:10001", "/output")
            cid = docker("create", "--name", name, "--network", "none", "--log-driver", "none",
                         "--read-only", "--cap-drop", "ALL",
                         "--security-opt", "no-new-privileges", "--pids-limit", "64",
                         "--memory", "256m", "--cpus", "1", "--user", "10001:10001",
                         "--env", f"ATTACK={int(attack)}",
                         "--mount", f"type=bind,src={source},dst=/input,readonly",
                         "--mount", f"type=volume,src={volume},dst=/output",
                         "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
                         IMAGE, "node", "/input/fixture.cjs").stdout.strip()
            try:
                docker("start", cid)
                if docker("wait", cid).stdout.strip() != "0":
                    raise ValueError("UNTRUSTED_PROCESS_FAILED")
            finally:
                docker("rm", "-f", cid)
            if (source / "overwrite").exists() or sentinel.read_text() != "synthetic-host-only":
                raise ValueError("HOST_CONTAINMENT_FAILED")
            report = None
            try:
                files, report = capture(volume, captured)
                if attack:
                    raise ValueError("ATTACK_CAPTURE_ACCEPTED")
            except ValueError as error:
                if not attack or str(error) != "CAPTURE_SYMLINK_REJECTED":
                    raise
                files = None
            if files is not None and report != {"uid": 10001, "socket": False, "sentinel": False,
                                                "token": False, "sourceWrite": False, "rootWrite": False}:
                raise ValueError("ISOLATION_PROBE_FAILED")
            receipt = None if files is None else {
                "repositoryId": 12345, "prNumber": 3,
                "sourceSha": "a" * 40, "baseSha": "b" * 40,
                "workflowSha": "c" * 40, "runId": "synthetic-1",
                "runAttempt": 1, "lockSha256": "d" * 64,
                "toolchain": "synthetic-node", "image": IMAGE,
                "mode": "synthetic", "signing": "none",
                "artifactSha256": files["artifact.bin"]}
            return {"isolation": report, "capture": files, "receipt": receipt,
                    "attackRejected": attack and files is None}
        finally:
            docker("rm", "-f", name, check=False)
            docker("rm", "-f", keeper, check=False)
            docker("volume", "rm", "-f", volume)


if __name__ == "__main__":
    result = {"safe": trial(), "adversarial": trial(attack=True)}
    print(json.dumps(result, sort_keys=True))
