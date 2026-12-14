import unittest

from policy_rag import PolicyRetriever, SCANNED_ANNEXURES


class PolicyRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retriever = PolicyRetriever()

    def test_only_customer_policy_documents_are_indexed(self):
        sources = {chunk["source"] for chunk in self.retriever.chunks}
        self.assertNotIn("Neostats Hackathon AI USECASE.pdf", sources)
        self.assertEqual(len(sources), 5)

    def test_scanned_annexures_are_searchable_with_original_citations(self):
        v2_source = "03_Cancellation_and_Refund_Policy_v2.pdf"
        refund_hits = self.retriever.search(
            "refund percentage 48 hours before pickup",
            source_filter={v2_source},
        )
        self.assertTrue(any(hit["page"] == 2 for hit in refund_hits))

        tier_source = "04_Late_Return_and_Damage_Penalty_Schedule.pdf"
        tier_hits = self.retriever.search(
            "gold customer thirty minute late return grace",
            source_filter={tier_source},
        )
        self.assertTrue(any(hit["page"] == 3 for hit in tier_hits))
        self.assertEqual(len(SCANNED_ANNEXURES), 2)

    def test_unrelated_question_returns_no_policy_evidence(self):
        self.assertEqual(
            self.retriever.search(
                "How do I check in to a hotel?",
            ),
            [],
        )


if __name__ == "__main__":
    unittest.main()
