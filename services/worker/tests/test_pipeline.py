import contextlib
import io
import json
import math
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dentro_worker import cameras, cli, frames, gpu, pipeline, publish, report, sandbox, server, train
from dentro_worker.errors import StepError, Stopped
from dentro_worker.frames import Sample, Video
from dentro_worker.sandbox import Limits
from dentro_worker.settings import SOLVER_IMAGE
from dentro_worker.state import Scene


class FramesTest(unittest.TestCase):
    def test_reads_ffmpeg_output(self):
        text = (
            "frame:0    pts:0       pts_time:0\nlavfi.blur=4.5\n"
            "frame:1    pts:512     pts_time:0.0333\nlavfi.blur=nan\n"
        )
        samples = frames.parse_blur(text)
        self.assertEqual((samples[0].index, samples[0].time, samples[0].blur), (0, 0.0, 4.5))
        self.assertTrue(math.isnan(samples[1].blur))

    def test_keeps_the_sharpest_of_each_stretch(self):
        samples = [Sample(i, i / 30, 1.0 if i % 10 == 4 else 5.0) for i in range(300)]
        chosen = frames.choose(samples, per_second=3, limit=400)
        self.assertEqual(len(chosen), 30)
        self.assertTrue(all(s.blur == 1.0 for s in chosen))

    def test_uses_time_not_frame_count_when_the_rate_varies(self):
        times = [i / 30 for i in range(150)] + [5 + i / 10 for i in range(50)]
        chosen = frames.choose([Sample(i, t, 1.0) for i, t in enumerate(times)], per_second=2, limit=400)
        self.assertAlmostEqual(sum(s.time < 5 for s in chosen) / len(chosen), 0.5, delta=0.1)

    def test_long_videos_respect_the_limit(self):
        samples = [Sample(i, i / 30, 1.0) for i in range(9000)]
        self.assertEqual(len(frames.choose(samples, per_second=3, limit=400)), 400)

    def test_unmeasurable_frames_are_skipped(self):
        samples = [Sample(i, i / 30, math.nan) for i in range(60)]
        self.assertEqual(frames.choose(samples, 3, 400), [])

    def test_rejects_bad_captures_with_a_reason(self):
        for video, code in (
            (Video(4, 1920, 1080, "h264", "bt709"), "too_short"),
            (Video(301, 1920, 1080, "h264", "bt709"), "too_long"),
            (Video(60, 848, 478, "h264", "bt709"), "too_small"),
            (Video(60, 7680, 4320, "hevc", "bt709"), "too_large"),
            (Video(60, 1920, 1080, "hevc", "arib-std-b67"), "hdr"),
        ):
            with self.assertRaises(StepError) as caught:
                frames.check(video)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(caught.exception.facts, {})
        frames.check(Video(95, 2160, 3840, "hevc", "bt709"))


class VideoTest(unittest.TestCase):
    def tags(self, path):
        command = ["ffprobe", "-v", "error", "-show_entries", "format_tags=location,comment", "-of", "csv=p=0", path]
        return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()

    def test_portrait_video_comes_out_upright_and_without_its_location(self):
        with tempfile.TemporaryDirectory() as folder:
            flat, video, out = Path(folder) / "flat.mp4", Path(folder) / "phone.mp4", Path(folder) / "out"
            out.mkdir()
            ffmpeg = ["ffmpeg", "-nostdin", "-v", "error"]
            source = ["-f", "lavfi", "-i", "testsrc2=size=854x480:rate=15:duration=11"]
            subprocess.run([*ffmpeg, *source, "-pix_fmt", "yuv420p", flat], check=True)
            tags = ["-metadata", "location=+28.1000-015.4000/", "-metadata", "comment=home"]
            subprocess.run([*ffmpeg, "-display_rotation", "90", "-i", flat, "-c", "copy", *tags, video], check=True)
            self.assertIn("+28.1000-015.4000", self.tags(video))

            facts: dict = {}
            frames.from_video(video, out, out / "log.txt", facts, per_second=3, limit=400, side=1920)
            images = sorted((out / "images").iterdir())
            self.assertEqual(len(images), facts["selected"])
            shown = frames.look(images[0])
            self.assertEqual((shown["width"], shown["height"]), (480, 854))
            for image in images[::8]:
                self.assertEqual(self.tags(image), "")
                self.assertFalse(b"Exif" in image.read_bytes())
            top, bottom = frames.edge_colours(out / "images")
            self.assertRegex(top + bottom, "^(#[0-9a-f]{6}){2}$")

    def test_files_that_are_not_videos_are_turned_away(self):
        """A playlist can make a careless ffmpeg read other files or call home."""
        tricks = {
            "playlist": "#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:0\n#EXTINF:60.0,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n",
            "concat": "ffconcat version 1.0\nfile /etc/passwd\nduration 60\n",
            "drawing": '<svg xmlns="http://www.w3.org/2000/svg"><image href="file:///etc/passwd"/></svg>',
            "empty": "",
        }
        for name, content in tricks.items():
            with tempfile.TemporaryDirectory() as folder, self.subTest(name):
                file = Path(folder) / "video.mp4"
                file.write_text(content)
                with self.assertRaises(StepError) as caught:
                    frames.probe(file)
                self.assertEqual(caught.exception.code, "not_a_video")
                self.assertNotIn("root:", str(caught.exception))

    def test_a_long_video_fills_the_quota(self):
        with tempfile.TemporaryDirectory() as folder:
            video, out = Path(folder) / "long.mp4", Path(folder) / "out"
            out.mkdir()
            source = ["-f", "lavfi", "-i", "testsrc2=size=640x480:rate=10:duration=150"]
            encode = ["-preset", "ultrafast", "-pix_fmt", "yuv420p"]
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *source, *encode, video], check=True)
            facts: dict = {}
            frames.from_video(video, out, out / "log.txt", facts, per_second=3, limit=400, side=1920)
            self.assertEqual((facts["selected"], len(list((out / "images").iterdir()))), (400, 400))

    def test_picks_exactly_the_chosen_frames(self):
        chosen = sorted({(i * i) % 2850 for i in range(400)})
        expression = compile(frames.one_of(chosen).replace("if(", "either("), "expression", "eval")
        names = {"either": lambda test, yes, no: yes if test else no, "lt": int.__lt__, "eq": int.__eq__}
        self.assertEqual([n for n in range(2850) if eval(expression, names | {"n": n})], chosen)


class CamerasTest(unittest.TestCase):
    times = {f"{i:05d}.jpg": i / 3 for i in range(90)}

    def test_says_when_it_got_lost(self):
        missing = [f"{i:05d}.jpg" for i in (3, *range(30, 45))]
        gaps = cameras.find_gaps(self.times, missing)
        self.assertEqual(len(gaps), 1)  # one lost frame on its own is not worth mentioning
        label, advice = cameras.verdict(74, 90, gaps)
        self.assertEqual(label, "usable")
        self.assertIn("0:10-0:14", advice)

    def test_a_gap_at_the_end_counts(self):
        self.assertEqual(len(cameras.find_gaps(self.times, [f"{i:05d}.jpg" for i in range(80, 90)])), 1)

    def test_no_two_versions_share_a_name(self):
        sizes = (80_000, 250_000, 1_000_000)
        self.assertEqual(publish.versions(sizes, 1_400_000), [80_000, 250_000, 1_000_000])
        self.assertEqual(publish.versions(sizes, 600_000), [80_000, 250_000, 600_000])
        self.assertEqual(publish.versions(sizes, 250_400), [80_000, 250_400])
        self.assertEqual(publish.versions(sizes, 80_999), [80_999])
        self.assertEqual(publish.versions(sizes, 4_900), [4_900])

    def test_labels(self):
        self.assertEqual(cameras.verdict(95, 100, []), ("good", ""))
        self.assertEqual(cameras.verdict(40, 100, [])[0], "poor")


class SandboxTest(unittest.TestCase):
    """Runs real containers: these limits are what stands between an upload and this computer."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "log.txt"

    def python(self, code, **options):
        limits = options.pop("limits", Limits(seconds=20, memory="256m", cpus=1))
        sandbox.run(
            SOLVER_IMAGE, ["-c", code], self.log, what="Trying", limits=limits, entrypoint=["python"], **options
        )
        return self.log.read_text()

    def test_there_is_no_way_out(self):
        said = self.python(
            "import os, socket\n"
            "print('interfaces', sorted(os.listdir('/sys/class/net')))\n"
            "print('capabilities', [line.split()[1] for line in open('/proc/self/status') if line.startswith('CapEff')])\n"
            "try: open('/opt/x', 'w')\n"
            "except OSError as error: print('root', error.strerror)\n"
            "print('home', os.listdir('/home'))\n"
            "print('first to go', open('/proc/self/oom_score_adj').read())\n"
        )
        self.assertIn("interfaces ['lo']", said)
        self.assertIn("capabilities ['0000000000000000']", said)
        self.assertIn("root Read-only file system", said)
        self.assertIn("home []", said)
        self.assertIn("first to go 1000", said)  # when memory runs out, before anything that its owner has open

    def test_too_much_memory_or_time_ends_it(self):
        with self.assertRaises(StepError) as caught:
            self.python("x = bytearray(600 << 20); print(len(x))")
        self.assertEqual(caught.exception.code, "internal")
        started = time.monotonic()
        with self.assertRaises(StepError) as caught:
            self.python("import time; time.sleep(30)", limits=Limits(seconds=2, memory="256m", cpus=1))
        self.assertEqual(caught.exception.code, "too_slow")
        self.assertLess(time.monotonic() - started, 15)

    def test_another_thread_can_stop_it(self):
        self.addCleanup(sandbox.STOP.clear)
        threading.Timer(1.5, sandbox.STOP.request, ["paused"]).start()
        started = time.monotonic()
        with self.assertRaisesRegex(Stopped, "paused"):
            self.python("import time; time.sleep(18)")
        self.assertLess(time.monotonic() - started, 10)
        with self.assertRaises(Stopped):  # nothing else starts until somebody clears it
            self.python("print('hello')")

    def test_stopping_works_even_while_it_is_starting(self):
        self.addCleanup(sandbox.STOP.clear)
        for moment in (0.0, 0.05, 0.1, 0.2, 0.4):
            sandbox.STOP.clear()
            threading.Timer(moment, sandbox.STOP.request, ["paused"]).start()
            started = time.monotonic()
            with self.assertRaises(Stopped):
                self.python("import time; time.sleep(18)")
            self.assertLess(time.monotonic() - started, 8, f"the order given after {moment} s was lost")

    def test_only_containers_without_an_owner_are_leftovers(self):
        def start(owner):
            name = f"dentro-test-{owner}"
            limits = Limits(seconds=30, memory="256m", cpus=1)
            argv = sandbox.command(SOLVER_IMAGE, name, limits, entrypoint=["python"])
            argv[argv.index(f"--label={sandbox.LABEL}={sandbox.OWNER}")] = f"--label={sandbox.LABEL}={owner}"
            subprocess.run(
                [*argv[:2], "--detach", *argv[2:], "-c", "import time; time.sleep(25)"], check=True, capture_output=True
            )
            self.addCleanup(sandbox.remove, name)
            return name

        ours, dead = start(sandbox.OWNER), start("999999999-1")
        sandbox.remove_leftovers()
        listing = subprocess.run(
            ["podman", "ps", "--all", "--format={{.Names}}"], capture_output=True, text=True
        ).stdout.split()
        self.assertIn(ours, listing)
        self.assertNotIn(dead, listing)


class GpuTest(unittest.TestCase):
    def test_refuses_while_a_game_holds_the_card(self):
        original, gpu.read_vram = gpu.read_vram, lambda: (12_000, 16_000)
        self.addCleanup(setattr, gpu, "read_vram", original)
        with self.assertRaisesRegex(StepError, "Close the game"):
            gpu.require_free()

    def process(self, proc, pid, name, megabytes, cgroup="user.slice"):
        folder = proc / str(pid)
        for kind in ("fd", "fdinfo"):
            (folder / kind).mkdir(parents=True)
        (folder / "comm").write_text(name + "\n")
        (folder / "cgroup").write_text(f"0::/{cgroup}\n")
        for fd in (3, 4):  # the same client shows up in several descriptors and counts once
            (folder / "fdinfo" / str(fd)).write_text(f"drm-client-id:\t{pid}\ndrm-total-vram:\t{megabytes << 10} KiB\n")
        (folder / "fdinfo" / "5").write_text("pos:\t0\n")
        # Number 2 was closed while we looked: games do that all the time.
        for fd, target in {
            2: "/dev/dri/renderD128",
            3: "/dev/dri/card1",
            4: "/dev/dri/renderD128",
            5: "/dev/null",
        }.items():
            (folder / "fd" / str(fd)).symlink_to(target)

    def test_tells_a_game_from_the_desktop_and_from_our_own_training(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            self.process(proc, 10, "plasmashell", 350)
            self.process(proc, 11, "brush-cli", 6000, "user.slice/libpod-abc.scope")
            self.assertEqual(gpu.vram_by_process(proc), {"plasmashell": 350})
            self.assertIsNone(gpu.game(gpu.vram_by_process(proc)))
            self.process(proc, 12, "aces", 5200)
            self.assertEqual(gpu.game(gpu.vram_by_process(proc)), "aces")


class TrainTest(unittest.TestCase):
    def test_quality_is_measured_along_the_way_and_at_the_end(self):
        command = train.Brush.command(train.Recipe(steps=30_000), seed=1, evaluate=True)
        self.assertEqual(command[command.index("--eval-every") + 1], 6000)
        command = train.Brush.command(train.Recipe(steps=7001), seed=1, evaluate=True)
        self.assertEqual(command[command.index("--eval-every") + 1], 7001)
        self.assertNotIn("--eval-every", train.Brush.command(train.Recipe(), seed=1, evaluate=False))

    def test_polishing_never_adds_splats(self):
        command = train.Brush.polish_command(250_000, 1)
        self.assertEqual(command[command.index("--max-splats") + 1], 250_000)
        self.assertEqual(command[command.index("--growth-stop-iter") + 1], 0)


class PublishTest(unittest.TestCase):
    def test_the_page_knows_where_pictures_were_lost(self):
        walk = [{"name": f"{n:05}.jpg", "p": [n, 0, 0], "q": [0, 0, 0, 1]} for n in (1, 2, 5, 6)]
        frames = publish.walk_to_show(walk, ["00000.jpg", "00003.jpg", "00004.jpg", "00007.jpg"])
        self.assertEqual([frame.get("lost", False) for frame in frames], [False, False, True, False])
        self.assertFalse(any("poor" in frame for frame in frames))  # places made before the points were counted

    def test_the_page_knows_what_did_not_come_out_well(self):
        walk = [{"name": f"{n:05}.jpg", "p": [n, 0, 0], "q": [0, 0, 0, 1], "points": p} for n, p in enumerate((900, 1000, 260, 280, 40, 2000, 1500))]
        frames = publish.walk_to_show(walk, [])
        self.assertEqual([n for n, frame in enumerate(frames) if frame.get("poor")], [2, 4])
        self.assertEqual(set(frames[0]), {"p", "q"})

    def test_the_sky_is_kept_apart_from_what_surrounds_the_walk(self):
        points = [(0, 1, 0), (12, 1, 0), (0, 900, 0), (5, 2, -9)]
        header = f"ply\nformat binary_little_endian 1.0\nelement vertex {len(points)}\n"
        header += "".join(f"property float {name}\n" for name in ("x", "y", "z", "opacity")) + "end_header\n"
        with tempfile.TemporaryDirectory() as folder:
            ply, near, far = (Path(folder) / name for name in ("all.ply", "near.ply", "far.ply"))
            rows = [struct.pack("<4f", *point, i) for i, point in enumerate(points)]
            ply.write_bytes(header.encode() + b"".join(rows))
            walk = [{"p": [0, 1.5, 0]}, {"p": [3, 1.5, 0]}]
            self.assertEqual(publish.split_near(ply, walk, near, far), (3, 1))
            self.assertEqual((publish.count_splats(near), publish.count_splats(far)), (3, 1))
            self.assertTrue(near.read_bytes().endswith(rows[0] + rows[1] + rows[3]))
            self.assertTrue(far.read_bytes().endswith(rows[2]))


class SceneTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "scene"

    def finish(self, scene, step, params):
        with scene.working(step, params) as (out, facts):
            (out / "made.txt").write_text(step)
            facts["made"] = step

    def test_resumes_after_a_crash_without_trusting_half_done_work(self):
        self.finish(Scene(self.root), "frames", {"n": 1})
        with self.assertRaises(RuntimeError), Scene(self.root).working("cameras", {}) as (out, _):
            (out / "half.txt").write_text("half")
            raise RuntimeError
        scene = Scene(self.root)
        self.assertTrue(scene.is_done("frames", {"n": 1}))
        self.assertFalse(scene.is_done("cameras", {}))
        self.finish(scene, "cameras", {})
        self.assertEqual([p.name for p in scene.path("cameras").iterdir()], ["made.txt"])

    def test_changing_a_step_invalidates_what_came_after(self):
        scene = Scene(self.root)
        for step in ("frames", "cameras", "train"):
            self.finish(scene, step, {})
        self.assertFalse(scene.is_done("cameras", {"mapper": "global"}))
        self.finish(scene, "cameras", {"mapper": "global"})
        self.assertFalse(Scene(self.root).is_done("train", {}))


class ProcessTest(unittest.TestCase):
    def test_the_video_never_outlives_its_step(self):
        for outcome in ("good", "bad"):
            with tempfile.TemporaryDirectory() as folder, self.subTest(outcome):
                scene, seen = Scene(Path(folder) / "scene"), []

                def read(video, out, *_, **__):
                    seen.append(video.read_text())
                    if outcome == "bad":
                        raise StepError("no", "hdr")

                original, frames.from_video = frames.from_video, read
                self.addCleanup(setattr, frames, "from_video", original)
                source = pipeline.Source({"id": 1}, fetch=lambda target: target.write_text("hostile"))
                options = pipeline.Options(until="frames")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.suppress(StepError):
                    pipeline.process(scene, source, options, name="x", title="x")
                self.assertEqual(seen, ["hostile"])
                self.assertFalse((scene.root / "video").exists())
                self.assertEqual("frames" in scene.steps, outcome == "good")


class BuildTest(unittest.TestCase):
    def test_another_video_never_takes_over_a_scene(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second, scenes = Path(folder) / "a.mp4", Path(folder) / "b.mp4", Path(folder) / "scenes"
            first.write_text("one")
            second.write_text("two")
            with Scene(scenes / "room").working("frames", {"source": cli.fingerprint(first)}) as (out, _):
                (out / "made.txt").write_text("from the first video")
            original, cli.SCENES = cli.SCENES, scenes
            self.addCleanup(setattr, cli, "SCENES", original)
            for redo in ([], ["--redo", "frames"]):
                said = io.StringIO()
                with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(["build", str(second), "--name", "room", *redo]), 1)
                self.assertIn("already comes from", said.getvalue())
            self.assertIn("frames", Scene(scenes / "room").steps)
            self.assertTrue((scenes / "room" / "frames" / "made.txt").exists())

    def test_a_credit_needs_a_safe_link(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(
                cli.main(["build", folder, "--name", "x", "--credit", "Somebody", "javascript:alert(1)"]), 1
            )
        self.assertIn("must start with https://", said.getvalue())


class ServerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.scenes, self.viewer, self.measurements = root / "scenes", root / "viewer", root / "measurements"
        public = self.scenes / "room" / "publish"
        public.mkdir(parents=True)
        (public / "scene.json").write_text('{"name": "room", "title": "Room"}')
        (public / "250k.spz").write_bytes(b"splats")
        (self.scenes / "room" / "steps.json").write_text("private")
        (self.viewer / "assets").mkdir(parents=True)
        (self.viewer / "index.html").write_text("<p>page")

    def start(self):
        paths = {"scenes": self.scenes, "viewer": self.viewer, "measurements": self.measurements}
        httpd = server.make_server(0, type("TestHandler", (server.Handler,), paths))
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.assertEqual(httpd.server_address[0], "127.0.0.1")
        return f"http://127.0.0.1:{httpd.server_address[1]}"

    def test_only_published_files_are_reachable(self):
        reach = lambda path: server.locate(path, self.scenes, self.viewer)
        self.assertTrue(reach("/scenes/room/250k.spz"))
        self.assertTrue(reach("/"))
        for path in (
            "/scenes/room/steps.json", "/scenes/room/../steps.json", "/scenes/room/%2e%2e%2fsteps.json",
            "/scenes/../../etc/passwd", "/assets/../index.html", "/scenes/room/publish/scene.json", "/etc/passwd",
        ):  # fmt: skip
            self.assertIsNone(reach(path), path)

    def test_serves_scenes_and_saves_measurements(self):
        base = self.start()
        listing = json.load(urllib.request.urlopen(f"{base}/scenes/index.json", timeout=5))
        self.assertEqual(listing, [{"name": "room", "title": "Room"}])
        self.assertEqual(urllib.request.urlopen(f"{base}/scenes/room/250k.spz", timeout=5).read(), b"splats")
        body = json.dumps({"scene": "room", "file": "250k.spz", "device": "SM A356B/x", "fps": 31}).encode()
        reply = urllib.request.urlopen(f"{base}/api/measurements", data=body, timeout=5)
        self.assertEqual(reply.status, 201)
        self.assertEqual([p.name for p in self.measurements.iterdir()], ["room__250k.spz__SM-A356B-x.json"])

    def test_measures_every_variant_in_one_tab_and_survives_a_crash(self):
        variants = [{"file": f"{n}k.spz", "format": "spz", "splats": n * 1000} for n in (100, 200, 300, 400)]
        scene = {"name": "room", "title": "Room", "variants": variants}
        (self.scenes / "room" / "publish" / "scene.json").write_text(json.dumps(scene))
        paths = {"scenes": self.scenes, "viewer": self.viewer, "measurements": self.measurements}
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        opened = []

        def page(query):
            """Behaves like the page, but dies when it is given 200k splats."""
            while query:
                splats = int(parse_qs(query)["splats"][0]) // 1000
                if splats == 200:
                    return
                body = {"scene": "room", "file": f"{splats}k.spz", "device": "d", "fps": 30, "fpsSlowest": 20}
                request = urllib.request.Request(f"http://127.0.0.1:{port}/api/measurements", json.dumps(body).encode())
                with urllib.request.urlopen(request, timeout=5) as reply:
                    query = json.load(reply)["next"]

        def open_page(query):
            opened.append(query)
            threading.Thread(target=page, args=(query,), daemon=True).start()

        handler = type("TestHandler", (server.Handler,), paths)
        with contextlib.redirect_stdout(io.StringIO()):
            done = server.measure(port, None, 0, open_page=open_page, handler=handler, patience=0.5)
        self.assertEqual((done, len(opened)), (3, 2))
        saved = sorted(p.name.split("__")[1] for p in self.measurements.iterdir())
        self.assertEqual(saved, ["100k.spz", "300k.spz", "400k.spz"])

    def test_rejects_measurements_that_try_to_escape(self):
        base = self.start()
        for body in (b"{}", b"not json", json.dumps({"scene": "../x", "file": "a.spz", "device": "d"}).encode()):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(f"{base}/api/measurements", data=body, timeout=5)
            self.assertEqual(caught.exception.code, 400)
            caught.exception.close()


class SmallThingsTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(cli.slug("Salón de la Abuela (1)"), "salon-de-la-abuela-1")
        self.assertEqual(cli.slug("../../etc"), "etc")

    def test_an_empty_report_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIn("Nothing has been processed", report.build(Path(folder), Path(folder)))


if __name__ == "__main__":
    unittest.main()
