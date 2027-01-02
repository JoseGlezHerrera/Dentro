"""The same place has to look the same in every picture, however much light the phone let in. Runs in the solver's container."""

import unittest

import light
import numpy as np


class Light(unittest.TestCase):
    def setUp(self) -> None:
        random = np.random.default_rng(1)
        self.stops = np.repeat([0.0, 3.0, 0.5, 4.0, 0.0, 2.0], 10)  # a phone going in and out of a shed
        self.stops -= np.median(self.stops)
        truth = random.normal(-3, 1.5, 800)
        # Each point is seen for a while, as happens when walking by.
        seen = [(f, p) for p in range(800) for f in range(p % 55, min(p % 55 + 12, 60))]
        self.frame, self.point = np.array(seen).T
        self.level = truth[self.point] + self.stops[self.frame] + random.normal(0, 0.1, len(seen))
        wrong = random.random(len(seen)) < 0.1
        self.level[wrong] += random.normal(0, 3, wrong.sum())  # reflections, and points that were mistaken for others

    def test_finds_how_much_light_each_picture_let_in(self) -> None:
        found = light.exposures(self.frame, self.point, self.level, 60)
        self.assertLess(np.abs(found - self.stops).max(), 0.25)

    def test_tells_the_colour_of_the_light_from_how_much_there_is(self) -> None:
        tint = np.outer(np.repeat([0.0, 0.5, -0.5, 0.0, 0.3, 0.0], 10), [1.0, 0.0, -1.0])  # from a lamp to a window
        level = np.column_stack([self.level, *(self.level + tint[self.frame, c] for c in range(3))])
        stops, found = light.differences(self.frame, self.point, level, 60)
        self.assertLess(np.abs(stops - self.stops).max(), 0.25)
        self.assertLess(np.abs(found - tint).max(), 0.05)
        self.assertGreater(light.spread(found), 0.9)

    def test_a_picture_that_shares_nothing_is_left_as_it_is(self) -> None:
        alone = light.exposures(np.append(self.frame, 60), np.append(self.point, 9999), np.append(self.level, 5.0), 61)
        self.assertLess(abs(alone[60]), 0.25)

    def test_a_point_ends_up_the_same_in_every_picture(self) -> None:
        curve = light.curve(self.stops)
        for amount in (0.02, 0.1, 0.4):
            ends = []
            for stop in np.unique(self.stops):
                value = round(float(light.shown(np.array(amount * 2.0**stop))) * 255)
                if light.BLACK < value < light.WHITE:
                    ends.append(int(light.table(stop, *curve)[value]))
            self.assertGreater(len(ends), 2)
            self.assertLessEqual(max(ends) - min(ends), 6, f"{amount}: {ends}")

    def test_with_the_same_light_nothing_changes(self) -> None:
        same = light.table(0.0, *light.curve(np.zeros(10)))
        self.assertLessEqual(np.abs(same.astype(int) - np.arange(256)).max(), 1)

    def test_what_was_in_the_dark_can_be_seen(self) -> None:
        middle, brightest, power = light.curve(self.stops)
        from_outside = light.shown(np.array(0.3 * 2.0 ** (self.stops.min() - self.stops.max())))  # in the shed, as the yard sees it
        self.assertLess(from_outside, 0.2)
        self.assertGreater(light.table(self.stops.min(), middle, brightest, power)[round(float(from_outside) * 255)], 60)

    def test_gives_back_the_contrast_and_the_colour(self) -> None:
        random = np.random.default_rng(2)
        before = np.clip(random.normal(115, 45, (6, 30, 20, 1)) + random.normal(0, 15, (6, 30, 20, 3)), 0, 255).astype(np.uint8)
        dull = (115 + (before - 115.0) * 0.7)
        grey = dull @ light.LUMA
        dull = (grey[..., None] + (dull - grey[..., None]) * 0.7).astype(np.uint8)
        fade = light.faded(before, dull)
        again = light.faded(before, light.vivid(dull, *fade))
        self.assertGreater(fade[1], 1.3)
        self.assertGreater(fade[2], 1.8)
        self.assertLess(again[1], 1.1)
        self.assertLess(again[2], 1.1)

    def test_nothing_is_burnt_nor_changes_order(self) -> None:
        greys = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 3, 1)
        ends = light.vivid(greys, 110.0, 1.5, 2.0)[:, 0].astype(int)
        self.assertEqual((ends[0], ends[110], ends[255]), (0, 110, 255))
        self.assertTrue((np.diff(ends) >= 0).all())
        self.assertGreater(ends[30], 8)
        same = light.vivid(greys, 110.0, 1.0, 1.0)[:, 0].astype(int)
        self.assertLessEqual(np.abs(same - np.arange(256)).max(), 1)


if __name__ == "__main__":
    unittest.main()
