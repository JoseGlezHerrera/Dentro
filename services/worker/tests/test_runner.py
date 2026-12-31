import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dentro_worker import gpu, runner, settings
from dentro_worker.api import Api, Refused, Unreachable, check_address
from dentro_worker.errors import StepError
from dentro_worker.sandbox import STOP

JOB = {
    "id": "11111111-1111-4111-8111-111111111111", "lease": "22222222-2222-4222-8222-222222222222",
    "place": "33333333-3333-4333-8333-333333333333", "lease_seconds": 0.3, "attempt": 1,
    "video": {"url": "http://localhost/video", "bytes": 5},
}  # fmt: skip
MADE = {
    "name": "scene", "title": "scene", "fovY": 58, "aspect": 0.56, "backdrop": ["#000000", "#ffffff"], "roamRadius": 0.8,
    "credits": [], "frames": [], "variants": [{"file": "250k.sog", "format": "sog", "splats": 1, "bytes": 6}],
}  # fmt: skip


class FakeApi:
    here = False

    def __init__(self, **answers):
        self.asked, self.sent, self.answers = [], [], answers

    def ask(self, path, **body):
        action = path.rsplit("/", 1)[-1]
        self.asked.append((action, body))
        answer = self.answers.get(action, {})
        if isinstance(answer, Exception):
            raise answer
        return answer

    def send(self, url, source):
        self.sent.append((url, source.read_bytes()))

    def download(self, url, target, size):
        target.write_bytes(b"video")

    def actions(self, *without):
        return [action for action, _ in self.asked if action not in without]


class Computer(unittest.TestCase):
    """A computer of its own, with a pipeline that does what each test needs."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name in ("JOBS", "STATUS", "PAUSED", "LOCK"):
            self.patch(runner, name, Path(folder.name) / name.lower())
        self.patch(runner, "free_memory", lambda: 16.0)
        self.addCleanup(STOP.clear)
        self.folder = runner.JOBS / JOB["place"]

    def patch(self, module, name, value):
        original = getattr(module, name)
        setattr(module, name, value)
        self.addCleanup(setattr, module, name, original)

    def pipeline(self, *steps, quality="good"):
        """Stands in for the real one: runs these functions and leaves a published scene."""

        def process(scene, source, options, *, tell, **_):
            for step in steps:
                step(scene, tell)
            with scene.working("cameras", {}) as (_, facts):
                facts |= {"quality": quality, "registered": 80, "images": 100, "gaps": [[1.0, 2.0]]}
            with scene.working("publish", {}) as (out, _):
                (out / "scene.json").write_text(json.dumps(MADE))
                (out / "250k.sog").write_bytes(b"splats")

        self.patch(runner, "process", process)

    def do(self, api, busy=lambda: None):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return runner.do(api, JOB, busy)

    @staticmethod
    def wait(scene, tell):
        """A long step that ends only when it is told to."""
        tell("train", 0.5)
        for _ in range(100):
            time.sleep(0.05)
            STOP.check()

    @staticmethod
    def frames(scene, _):
        """A step that finishes and leaves pictures behind."""
        with scene.working("frames", {}) as (out, _facts):
            (out / "00000.jpg").write_bytes(b"somebody's home")


class JobTest(Computer):
    """What the worker tells the API, and what it leaves on this computer, in every way a job can end."""

    def test_a_good_job_is_delivered_and_wiped(self):
        self.pipeline()
        api = FakeApi(outputs={"250k.sog": "https://files/250k.sog"})
        self.assertEqual(self.do(api), "done")
        self.assertEqual(api.actions("beat"), ["outputs", "done"])
        self.assertEqual(api.sent, [("https://files/250k.sog", b"splats")])
        done = api.asked[-1][1]
        self.assertEqual((done["lease"], done["warning"]), (JOB["lease"], None))
        self.assertNotIn("title", done["scene"])
        self.assertFalse(self.folder.exists())

    def test_a_weak_recording_is_delivered_with_a_warning(self):
        self.pipeline(quality="usable")
        api = FakeApi(outputs={"250k.sog": "https://files/250k.sog"})
        self.do(api)
        self.assertEqual(
            api.asked[-1][1]["warning"], {"code": "lost", "placed": 80, "total": 100, "gaps": [[1.0, 2.0]]}
        )

    def test_a_bad_recording_is_not_tried_again(self):
        def bad(*_):
            raise StepError("too long", "too_long", seconds=400, longest=300)

        self.pipeline(bad)
        api = FakeApi()
        self.assertEqual(self.do(api), "failed: too_long")
        self.assertEqual(
            api.asked[-1],
            ("failed", {"lease": JOB["lease"], "problem": {"code": "too_long", "seconds": 400}, "retry": False}),
        )
        self.assertFalse(self.folder.exists())

    def test_our_own_faults_are_tried_again(self):
        for error in (StepError("exit 1"), ZeroDivisionError()):

            def broken(*_, error=error):
                raise error

            self.pipeline(broken)
            api = FakeApi()
            self.do(api)
            self.assertEqual(
                api.asked[-1][1] | {"lease": ""}, {"lease": "", "problem": {"code": "internal"}, "retry": True}
            )

    def test_somebody_starts_playing(self):
        self.pipeline(self.frames, self.wait)
        api, started = FakeApi(), time.monotonic()
        ended = self.do(
            api, busy=lambda: "aces is using the graphics card" if time.monotonic() - started > 0.5 else None
        )
        self.assertEqual(ended, "handed back: aces is using the graphics card")
        self.assertEqual(api.actions()[-1], "release")
        self.assertIn("beat", api.actions())
        self.assertTrue((self.folder / "frames" / "00000.jpg").exists())  # it goes on from here later
        self.assertLess(time.monotonic() - started, 4)

    def test_our_own_training_fills_the_card_and_that_does_not_stop_it(self):
        self.patch(runner, "TRAINER", "brush")
        self.patch(gpu, "read_vram", lambda: (15_000, 16_000))
        self.patch(gpu, "game", lambda: None)
        self.assertEqual(runner.no_room(), "the graphics card is full")
        self.assertIsNone(runner.needed_elsewhere())
        self.pipeline(lambda scene, tell: time.sleep(0.4))
        api = FakeApi(outputs={"250k.sog": "https://files/250k.sog"})
        self.assertEqual(self.do(api, busy=runner.needed_elsewhere), "done")
        self.patch(gpu, "game", lambda: "Wow.exe")
        self.assertEqual(runner.needed_elsewhere(), "Wow.exe is using the graphics card")

    def test_it_leaves_before_the_computer_runs_out_of_memory(self):
        self.patch(gpu, "game", lambda: None)
        self.patch(gpu, "read_vram", lambda: (1_000, 16_000))
        self.pipeline(self.frames, self.wait)
        self.assertIsNone(runner.no_room())
        self.patch(runner, "free_memory", lambda: 6.0)
        self.assertEqual(runner.no_room(), "the computer is short of memory")
        self.assertIsNone(runner.needed_elsewhere())  # not enough to start, and no reason to stop: it is us who took it
        self.patch(runner, "free_memory", lambda: 1.2)
        api = FakeApi()
        ended = self.do(api, busy=runner.needed_elsewhere)
        self.assertEqual(ended, "handed back: the computer is running out of memory")
        self.assertEqual(api.actions()[-1], "release")
        self.assertTrue((self.folder / "frames" / "00000.jpg").exists())

    def test_not_knowing_who_uses_the_card_does_not_lose_the_job(self):
        def broken():
            raise OSError("the driver is restarting")

        self.pipeline(lambda scene, tell: time.sleep(0.5))
        api = FakeApi(outputs={"250k.sog": "https://files/250k.sog"})
        self.assertEqual(self.do(api, busy=broken), "done")
        self.assertIn("beat", api.actions())

    def test_a_result_that_makes_no_sense_is_worked_out_again(self):
        self.pipeline(self.frames)
        api = FakeApi(outputs={"250k.sog": "https://files/250k.sog"}, done=Refused(422, "invalid", "scene.frames.3.p.0"))
        self.assertEqual(self.do(api), "failed: 422 invalid scene.frames.3.p.0")
        self.assertEqual(api.asked[-1], ("failed", {"lease": JOB["lease"], "problem": {"code": "internal"}, "retry": True}))
        self.assertFalse(self.folder.exists())

    def test_what_is_finished_stays_when_only_a_file_is_missing(self):
        self.pipeline(self.frames)
        api = FakeApi(outputs={"250k.sog": "https://files/250k.sog"}, done=Refused(409, "missing_file"))
        self.assertEqual(self.do(api), "failed: 409 missing_file")
        self.assertTrue(self.folder.exists())

    def test_the_owner_deletes_it_half_way(self):
        self.pipeline(self.frames, self.wait)
        api = FakeApi(beat=Refused(410, "gone"))
        self.assertEqual(self.do(api), "deleted by its owner")
        self.assertEqual(api.actions("beat"), [])
        self.assertFalse(self.folder.exists())

    def test_it_keeps_working_while_the_connection_is_down(self):
        self.pipeline(lambda scene, tell: time.sleep(0.5))
        api = FakeApi(beat=Unreachable("cut"), outputs={"250k.sog": "https://files/250k.sog"})
        self.assertEqual(self.do(api), "done")
        self.assertGreater(api.actions().count("beat"), 2)


class WorkerTest(Computer):
    def turn(self, worker):
        self.patch(runner, "ASK_EVERY", 0.0)
        self.patch(runner, "LOOK_EVERY", 0.0)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            worker.turn()
        return said.getvalue()

    def test_pausing_means_not_even_asking(self):
        runner.PAUSED.touch()
        api = FakeApi()
        self.assertIn("paused", self.turn(runner.Worker(api)))
        self.assertEqual(api.asked, [])
        self.assertIn("Paused", runner.describe(path=runner.STATUS))

    def test_asks_with_the_last_bell_and_wipes_what_is_gone(self):
        kept, gone = runner.JOBS / "kept", runner.JOBS / "gone"
        for folder in (kept, gone):
            folder.mkdir(parents=True)
        api = FakeApi(claim={"bell": "one", "job": None, "gone": ["gone"], "again_in": 60})
        worker = runner.Worker(api, lambda: None)
        self.turn(worker)
        self.turn(worker)
        self.assertEqual([body["bell"] for _, body in api.asked], [None, "one"])
        self.assertEqual(api.asked[0][1]["keeping"], ["gone", "kept"])
        self.assertTrue(kept.exists())
        self.assertFalse(gone.exists())

    def test_there_is_only_one_worker(self):
        with runner.only_one(), self.assertRaisesRegex(StepError, "already"), runner.only_one():
            self.fail("two at once")
        with runner.only_one():
            pass

    def test_an_api_that_is_down_does_not_end_the_worker(self):
        self.assertIn("does not answer", self.turn(runner.Worker(FakeApi(claim=Unreachable("no route")), lambda: None)))


class ApiTest(unittest.TestCase):
    """The client against a server that behaves badly on purpose."""

    def serve(self, *answers):
        left, seen = list(answers), []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                seen.append((self.command, self.headers.get("Range"), self.headers.get("Authorization")))
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, headers, body = left.pop(0)
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            do_POST = do_PUT = do_GET

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_address[1]}", seen

    def download(self, size, *answers):
        with tempfile.TemporaryDirectory() as folder:
            url, seen = self.serve(*answers)
            target = Path(folder) / "video"
            Api.download(url, target, size)
            return target.read_bytes(), seen

    def test_a_download_that_is_cut_goes_on_where_it_was(self):
        content, seen = self.download(
            10, (200, {"Content-Length": "10"}, b"01234"), (206, {"Content-Length": "5"}, b"56789")
        )
        self.assertEqual(content, b"0123456789")
        self.assertEqual([asked for _, asked, _ in seen], ["bytes=0-", "bytes=5-"])

    def test_a_video_larger_than_said_is_dropped(self):
        with self.assertRaises(Refused):
            self.download(4, (200, {"Content-Length": "10"}, b"0123456789"))

    def test_answers_are_told_apart(self):
        base, _ = self.serve(
            (200, {}, b'{"job": null}'), (204, {}, b""), (410, {}, b'{"error": "gone"}'), (503, {}, b"<html>"), (200, {}, b"<html>"),
            (302, {"Location": "http://127.0.0.1:1/elsewhere"}, b""), (422, {}, b'{"error": "invalid", "fields": ["scene.frames.3.p.0"]}'),
        )  # fmt: skip
        api = Api(base, "key")
        self.assertEqual(api.ask("/claim"), {"job": None})
        self.assertEqual(api.ask("/x"), {})
        with self.assertRaises(Refused) as caught:
            api.ask("/x")
        self.assertEqual(caught.exception.code, "gone")
        for _ in range(2):
            with self.assertRaises(Unreachable):
                api.ask("/x")
        with self.assertRaises(Refused):  # the key never follows a redirect
            api.ask("/x")
        with self.assertRaisesRegex(Refused, r"^422 invalid scene\.frames\.3\.p\.0$"):  # or nobody would know why
            api.ask("/x")

    def test_the_key_only_travels_encrypted(self):
        for address in (
            "http://dentro.example",
            "ftp://localhost",
            "file:///etc/passwd",
            "http://localhost.evil.example",
        ):
            with self.assertRaises(ValueError):
                check_address(address)
        check_address("https://dentro.example")
        check_address("http://localhost:8000")


class AccountTest(unittest.TestCase):
    def test_reads_the_file_and_lets_the_environment_win(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "worker.env"
            file.write_text("# where\nDENTRO_API=https://one.example\nDENTRO_WORKER_TOKEN=a=b\n")
            original, settings.CONFIG = settings.CONFIG, file
            self.addCleanup(setattr, settings, "CONFIG", original)
            self.assertEqual(settings.worker_account(), ("https://one.example", "a=b"))


if __name__ == "__main__":
    unittest.main()
