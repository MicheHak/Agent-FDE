#!/usr/bin/env python3
"""Tests locaux, sans accès fournisseur ni dépendance externe."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError


class MonitorServerTest(unittest.TestCase):
    def test_reserved_ports_quiet_logs_and_pause(self):
        script = str(Path(__file__).with_name("monitor-server.py"))
        with tempfile.TemporaryDirectory(prefix="harness-monitor-test-") as temporary:
            root = Path(temporary).resolve()
            projects = [root / "project-a", root / "project-b"]
            for index, project in enumerate(projects):
                project.mkdir()
                (project / "harness-monitor.html").write_text("monitor-" + str(index), encoding="utf-8")
            processes = []
            try:
                urls = []
                for index, project in enumerate(projects):
                    process = subprocess.Popen([sys.executable, script, "--directory", str(project)],
                                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    processes.append(process)
                    output = queue.Queue()
                    threading.Thread(target=lambda p=process, q=output: q.put(p.stdout.readline()), daemon=True).start()
                    url = output.get(timeout=15).strip()
                    self.assertTrue(url.startswith("http://127.0.0.1:"), url)
                    urls.append(url)
                    self.assertEqual(urlopen(url, timeout=5).read(), ("monitor-" + str(index)).encode())
                self.assertNotEqual(urls[0], urls[1])
                for index, project in enumerate(projects):
                    saved = (project / "logs/monitor.state").read_text()
                    self.assertIn(urls[index], saved)
                    self.assertNotIn(urls[1 - index], saved)
                endpoint = urls[0].replace("harness-monitor.html", "monitor-state.json")
                self.assertFalse(json.load(urlopen(endpoint, timeout=5))["locked"])
                (projects[0] / ".lock").mkdir()
                (projects[0] / ".lock/pause").touch()
                state = json.load(urlopen(endpoint, timeout=5))
                self.assertTrue(state["locked"] and state["pausing"])
                other_endpoint = urls[1].replace("harness-monitor.html", "monitor-state.json")
                other_state = json.load(urlopen(other_endpoint, timeout=5))
                self.assertFalse(other_state["locked"] or other_state["pausing"])
                self.assertNotEqual(state["port"], other_state["port"])
                log = projects[0] / "logs/large.jsonl"
                log.write_bytes(b"a" * 10000)
                log_url = urls[0].replace("harness-monitor.html", "logs/large.jsonl")
                with urlopen(Request(log_url, headers={"Range": "bytes=9900-"}), timeout=5) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers["Content-Range"], "bytes 9900-9999/10000")
                    self.assertEqual(response.read(), b"a" * 100)
                with log.open("ab") as stream:
                    stream.write(b"new")
                with urlopen(Request(log_url, headers={"Range": "bytes=10000-"}), timeout=5) as response:
                    self.assertEqual(response.read(), b"new")
                for content, offset in [(b"short", 10003), (b"", 0)]:
                    log.write_bytes(content)
                    with self.assertRaises(HTTPError) as caught:
                        urlopen(Request(log_url, headers={"Range": "bytes={}-".format(offset)}), timeout=5)
                    self.assertEqual(caught.exception.code, 416)
                    self.assertEqual(caught.exception.headers["Content-Range"], "bytes */{}".format(len(content)))
                    caught.exception.close()
                log.write_bytes(b"0123456789")
                with urlopen(Request(log_url, headers={"Range": "bytes=2-4"}), timeout=5) as response:
                    self.assertEqual(response.read(), b"234")
                with urlopen(Request(log_url, headers={"Range": "bytes=2-4"}, method="HEAD"), timeout=5) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers["Content-Length"], "3")
                    self.assertEqual(response.read(), b"")
                try:
                    urlopen(urls[0].replace("harness-monitor.html", "absent"), timeout=5)
                    self.fail("une ressource absente doit répondre 404")
                except HTTPError as error:
                    self.assertEqual(error.code, 404)
                    error.close()
            finally:
                for process in processes:
                    process.terminate()
                    _, errors = process.communicate(timeout=10)
                    self.assertEqual(errors, "")
                # Arrêté proprement, le serveur ne laisse pas de port mort derrière
                # lui (#30). Windows : terminate() est un TerminateProcess, sans signal.
                if os.name != "nt":
                    for project in projects:
                        self.assertFalse((project / "logs/monitor.state").exists())

    def test_foreign_host_and_escaping_link_are_refused(self):
        script = str(Path(__file__).with_name("monitor-server.py"))
        with tempfile.TemporaryDirectory(prefix="harness-monitor-test-") as temporary:
            root = Path(temporary).resolve()
            project = root / "project"
            (project / "logs").mkdir(parents=True)
            (project / "harness-monitor.html").write_text("monitor", encoding="utf-8")
            secret = root / "secret.txt"
            secret.write_text("credentials", encoding="utf-8")
            try:
                (project / "logs" / "link.txt").symlink_to(secret)
            except OSError:
                self.skipTest("symlinks unavailable on this machine")
            process = subprocess.Popen([sys.executable, script, "--directory", str(project)],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                output = queue.Queue()
                threading.Thread(target=lambda: output.put(process.stdout.readline()), daemon=True).start()
                url = output.get(timeout=15).strip()
                port = url.split(":")[2].split("/")[0]
                with urlopen(url, timeout=5) as response:
                    self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                for target, headers, code in [
                    (url, {"Host": "evil.example:" + port}, 403),
                    (url.replace("harness-monitor.html", "logs/link.txt"), {}, 404),
                ]:
                    with self.assertRaises(HTTPError) as caught:
                        urlopen(Request(target, headers=headers), timeout=5)
                    self.assertEqual(caught.exception.code, code, target)
                    caught.exception.close()
            finally:
                process.terminate()
                process.communicate(timeout=10)


if __name__ == "__main__":
    unittest.main()
