"""Unit tests for main.py CLI helpers."""

import unittest

from main import extract_shortcode, main, parse_args


class TestMain(unittest.TestCase):
    def test_extract_shortcode_from_post_url(self) -> None:
        self.assertEqual(
            extract_shortcode("https://www.instagram.com/p/C9abc123XYZ/?utm_source=ig_web_copy_link"),
            "C9abc123XYZ",
        )

    def test_extract_shortcode_from_reel_url(self) -> None:
        self.assertEqual(
            extract_shortcode("https://www.instagram.com/reel/D1xyz987ABC/"),
            "D1xyz987ABC",
        )

    def test_extract_shortcode_raw(self) -> None:
        self.assertEqual(extract_shortcode("  AbC123_-  "), "AbC123_-")

    def test_parse_args_profile(self) -> None:
        args = parse_args(["--profile", "natgeo", "--max-count", "5"])
        self.assertEqual(args.profile, "natgeo")
        self.assertEqual(args.max_count, 5)

    def test_invalid_max_count_returns_2(self) -> None:
        self.assertEqual(main(["--profile", "natgeo", "--max-count", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
