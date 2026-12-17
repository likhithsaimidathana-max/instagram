"""Unit tests for app.validators URL parsing, error checks, and batch deduplication."""

import unittest

from app.validators import ValidationError, parse_batch_inputs, parse_target


class TestValidators(unittest.TestCase):
    def test_parse_profile_formats(self) -> None:
        self.assertEqual(parse_target("https://www.instagram.com/natgeo/").identifier, "natgeo")
        self.assertEqual(parse_target("instagram.com/nasa/reels/").identifier, "nasa")
        self.assertEqual(parse_target("@earthpix").identifier, "earthpix")
        self.assertEqual(parse_target("natgeo", expected_kind="profile").kind, "profile")

    def test_parse_post_reel_tv_and_hashtag(self) -> None:
        post = parse_target("https://www.instagram.com/p/C9abc123XYZ/?utm_source=ig_web")
        self.assertEqual((post.kind, post.identifier), ("post", "C9abc123XYZ"))

        reel = parse_target("https://www.instagram.com/reel/D1xyz987ABC/")
        self.assertEqual((reel.kind, reel.identifier), ("reel", "D1xyz987ABC"))

        tv = parse_target("https://www.instagram.com/tv/E2tv987ABC/")
        self.assertEqual((tv.kind, tv.identifier), ("tv", "E2tv987ABC"))

        tag_url = parse_target("https://www.instagram.com/explore/tags/photography/")
        self.assertEqual((tag_url.kind, tag_url.identifier), ("hashtag", "photography"))
        self.assertEqual(parse_target("#Landscape").identifier, "Landscape")

    def test_invalid_urls_raise_validation_error(self) -> None:
        invalid_samples = [
            "",
            "   ",
            "https://example.com/natgeo/",
            "https://www.instagram.com/",
            "https://www.instagram.com/stories/natgeo/123/",
            "https://www.instagram.com/explore/",
            "invalid user name!",
        ]
        for sample in invalid_samples:
            with self.subTest(sample=sample):
                with self.assertRaises(ValidationError):
                    parse_target(sample)

    def test_batch_deduplication_and_mixed_inputs(self) -> None:
        raw = "\n".join(
            [
                "https://www.instagram.com/natgeo/",
                "@NatGeo",
                "https://www.instagram.com/p/AbCdEf123/",
                "https://www.instagram.com/reel/AbCdEf123/",
                "#sunset",
                "https://not-instagram.org/test",
            ]
        )
        result = parse_batch_inputs(raw)
        self.assertEqual(len(result.valid_targets), 3)
        self.assertEqual(len(result.duplicates_in_batch), 2)
        self.assertEqual(len(result.invalid_items), 1)


if __name__ == "__main__":
    unittest.main()
