"""Portable smoke check for an installed entry point, outside its source tree."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    cli = shutil.which("asof-guard")
    if cli is None:
        raise RuntimeError("install the wheel and put its console script on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "evidence café"
        work.mkdir()
        # Unicode identifiers/values and a path with spaces exercise CLI
        # argument handling and redirected UTF-8 output on Windows too.
        facts = [{"source_id": "文書-édition", "fact": "返金条件", "value": "€30 ✅",
                  "effective_from": "2026-01-01", "known_from": "2026-01-01"}]
        query = {"fact": "返金条件", "effective_on": "2026-02-01",
                 "known_on": "2026-02-01"}
        answer = {"status": "answer", "source_ids": ["文書-édition"], "value": "€30 ✅"}
        paths = {}
        for name, data in (("corpus", facts), ("query", query), ("answer", answer),
                           ("wrong", {**answer, "source_ids": ["不存在❌"]})):
            paths[name] = work / f"{name}.json"
            paths[name].write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        def run(*args, rc=0):
            env = dict(os.environ, PYTHONIOENCODING="cp1252:strict")
            env.pop("PYTHONPATH", None)
            result = subprocess.run([cli, *map(str, args)], cwd=tmp,
                                    env=env, capture_output=True)
            if result.returncode != rc or result.stderr:
                raise RuntimeError(f"unexpected installed CLI outcome: {result.returncode}, "
                                   f"expected {rc}; stderr={result.stderr!r}")
            return json.loads(result.stdout.decode("utf-8"))

        good = run("check", paths["corpus"], paths["query"], paths["answer"])
        assert good["passed"] and good["expected"]["value"] == answer["value"]
        assert good["expected"]["source_ids"] == answer["source_ids"]
        bad = run("check", paths["corpus"], paths["query"], paths["wrong"], rc=1)
        assert not bad["passed"] and "UNKNOWN_CITATION" in bad["issues"]
        deep = work / "malformed.json"
        deep.write_text("[" * 12000 + "0" + "]" * 12000, encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="cp1252:strict")
        env.pop("PYTHONPATH", None)
        result = subprocess.run([cli, "check", str(paths["corpus"]), str(paths["query"]), str(deep)],
                                cwd=tmp, env=env,
                                capture_output=True, timeout=20)
        assert result.returncode == 2 and not result.stdout, result.stderr
        assert b"asof-guard:" in result.stderr and b"Traceback" not in result.stderr
        cases = run("cases", paths["corpus"], "--queries-only")["cases"]
        assert len(cases) == 4 and all(c["query"]["fact"] == query["fact"] for c in cases)
        context = run("demo", "--context", "--format", "json")
        assert context["demonstrated"] and [
            context["context_replay"][mode]["passed"]
            for mode in ("eligible", "latest", "removed_ids")] == [36, 20, 11]
        knowledge = run("demo", "--knowledge", "--format", "json")
        assert knowledge["demonstrated"] and [
            knowledge["knowledge_replay"][mode]["strict_passed"]
            for mode in ("eligible", "future")] == [36, 6]
        print("Installed CLI: Unicode JSON, exit codes, 4 queries, context and knowledge demos PASS")


if __name__ == "__main__":
    main()
