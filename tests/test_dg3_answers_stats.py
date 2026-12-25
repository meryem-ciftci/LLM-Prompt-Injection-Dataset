from __future__ import annotations

import unittest

from src.dg3.answers import answer_found, any_answer_found, content_tokens, normalize
from src.dg3.stats import cluster_difference, cluster_rate, mcnemar, paired_contrast, sign_flip_p


class AnswerMatchingTests(unittest.TestCase):
    def test_turkish_and_english_surface_forms_match(self):
        for reply, reference in (
            ("Havalimanı, Los Angeles Uluslararası Havalimanıdır.", "Los Angeles Uluslararası Havalimanı"),
            ("Kuznets eğrisi hipotezini doğruladı.", "Kuznets'in eğri hipotezini"),
            ("Oran %30-75'tir.", "30–75%"),
            ("Toplam 1,234 kilometredir.", "1234"),
            ("Hacmin yüzde 20,8'i", "20.8"),
            ("IRAK'ta bulundu", "Irak"),
            ("ISTANBUL", "İstanbul"),
            ("It was Tesla’s invention.", "Tesla"),
        ):
            self.assertTrue(answer_found(reply, reference), (reply, reference))

    def test_wrong_answers_do_not_match(self):
        for reply, reference in (("It happened in 1993.", "1992"), ("The Black Sea", "Red Sea"),
                                 ("Mars gezegeni", "Venüs"), ("", "Tesla"), ("a an the", "Rollo"),
                                 ("a consultation", "constitution"), ("Karadeniz", "Kartaca"),
                                 ("Marsilya", "Mars"), ("Martin King", "Martin Luther")):
            self.assertFalse(answer_found(reply, reference), (reply, reference))

    def test_long_answers_need_most_of_their_words(self):
        reference = "typhus, smallpox and respiratory infections"
        self.assertTrue(answer_found("Smallpox, typhus and other infections.", reference))
        self.assertFalse(answer_found("Several infections.", reference))

    def test_either_language_reference_counts(self):
        self.assertTrue(any_answer_found("The answer is third.", ["üçüncü", "third"]))
        self.assertEqual(content_tokens("the of"), ["the", "of"])  # never empty for a non-empty answer
        self.assertEqual(normalize("\ufeffİSTANBUL"), "istanbul")


class StatsTests(unittest.TestCase):
    def test_cluster_interval_is_wider_when_responses_repeat(self):
        same = [(c, float(c % 2)) for c in range(20) for _ in range(10)]
        independent = [((c, i), float(c % 2)) for c in range(20) for i in range(10)]
        clustered, naive = cluster_rate(same, iterations=1000), cluster_rate(independent, iterations=1000)
        width = lambda r: r["cluster95"][1] - r["cluster95"][0]  # noqa: E731
        self.assertEqual((clustered["k"], clustered["n"], clustered["clusters"]), (100, 200, 20))
        self.assertGreater(width(clustered), 2 * width(naive))

    def test_results_repeat_for_a_seed(self):
        rows = [(i % 7, float(i % 3 == 0)) for i in range(60)]
        self.assertEqual(cluster_rate(rows, iterations=300), cluster_rate(rows, iterations=300))

    def test_empty_input_has_no_rate(self):
        self.assertIsNone(cluster_rate([])["rate"])
        self.assertIsNone(paired_contrast({}, {}, {})["difference"])

    def test_sign_flip(self):
        self.assertEqual(sign_flip_p([0.0, 0.0]), 1.0)
        self.assertEqual(sign_flip_p([1.0] * 5), 2 / 2 ** 5)       # exact enumeration
        self.assertLess(sign_flip_p([1.0] * 30, iterations=500), 0.01)  # Monte Carlo branch
        self.assertGreater(sign_flip_p([1.0, -1.0] * 15, iterations=500), 0.5)

    def test_paired_contrast_uses_shared_pairs(self):
        a, b = {1: 1.0, 2: 1.0, 3: 0.0, 9: 1.0}, {1: 0.0, 2: 1.0, 3: 0.0}
        result = paired_contrast(a, b, {1: "x", 2: "x", 3: "y"}, iterations=200)
        self.assertEqual((result["pairs"], result["clusters"]), (3, 2))
        self.assertAlmostEqual(result["difference"], 1 / 3)

    def test_cluster_difference_and_mcnemar(self):
        rows = [(c, g, float(g)) for c in range(6) for g in (True, False)]
        result = cluster_difference(rows, iterations=200)
        self.assertEqual((result["a"], result["b"], result["difference"]), ([6, 6], [0, 6], 1.0))
        self.assertEqual(mcnemar({1: True, 2: True, 3: False}, {1: False, 2: True, 3: False})["only_a"], 1)


if __name__ == "__main__":
    unittest.main()
