
from collections.abc import Generator, Iterator
from contextlib import closing

from backend.app.rag.rag_pipeline import RAGPipeline
from backend.app.agents.evidence_evaluator import EvidenceEvaluator
from backend.app.agents.recovery_planner import RecoveryPlanner


class AdaptiveRAG:
    """Evidence-aware adaptive retrieval with unified recovery."""

    PARTIAL_PREFIX = (
        "The uploaded documents provide "
        "only partial information:\n\n"
    )

    INSUFFICIENT_ANSWER = (
        "I couldn't establish sufficient "
        "evidence in the uploaded documents "
        "to answer this question."
    )

    def __init__(
        self,
        rag_pipeline=None,
        evidence_evaluator=None,
        recovery_planner=None,
    ):

        self.rag = rag_pipeline or RAGPipeline()

        self.evaluator = (
            evidence_evaluator or EvidenceEvaluator()
        )

        self.planner = (
            recovery_planner or RecoveryPlanner()
        )

    @staticmethod
    def merge_chunks(
        original_chunks: list[dict],
        new_chunks: list[dict],
    ) -> list[dict]:

        merged = {}

        for chunk in original_chunks + new_chunks:

            metadata = chunk["metadata"]

            key = (
                metadata["document_id"],
                metadata["chunk_index"],
            )

            if key not in merged:
                merged[key] = chunk

        return list(merged.values())

    def prepare_evidence(
        self,
        question: str,
        allow_empty_recovery: bool = True,
    ) -> Generator[dict, None, dict]:
        """Prepare adaptive evidence while yielding progress events."""

        question = question.strip()

        if not question:
            raise ValueError("Question cannot be empty.")

        # 1. Initial semantic retrieval.

        yield {
            "stage": "retrieval",
            "message": "Searching your knowledge base...",
        }

        chunks = self.rag.retrieve(question)

        initial_count = len(chunks)

        yield {
            "stage": "evidence_evaluation",
            "message": (
                f"Evaluating {initial_count} "
                "retrieved document chunks..."
            ),
        }

        evaluation = self.evaluator.evaluate(
            question,
            chunks,
        )

        initial_status = evaluation["status"]

        rewritten_query = None
        subqueries = []
        retry_count = 0
        additional_searches = 0
        recovery_strategy = "none"

        # 2. Evidence-aware recovery planning.

        if (
            evaluation["status"] in {
                "partial",
                "insufficient",
            }
            and (
                initial_count > 0
                or allow_empty_recovery
            )
            and self.rag.vector_store.count() > 0
        ):

            yield {
                "stage": "recovery_planning",
                "message": (
                    "Checking alternative retrieval "
                    "strategies..."
                ),
            }

            plan = self.planner.plan(
                question=question,
                evidence_reason=evaluation["reason"],
            )

            strategy = plan["strategy"]
            queries = plan["queries"]

            new_chunks = []

            # 3. Query rewriting.

            if (
                strategy == "query_rewriting"
                and len(queries) == 1
            ):

                recovery_strategy = "query_rewriting"

                rewritten_query = queries[0]

                yield {
                    "stage": "query_rewriting",
                    "message": (
                        "Searching with an improved "
                        "query..."
                    ),
                }

                new_chunks = self.rag.retrieve(
                    rewritten_query
                )

                additional_searches = 1

            # 4. Query decomposition.

            elif (
                strategy == "query_decomposition"
                and len(queries) >= 2
            ):

                recovery_strategy = "query_decomposition"

                subqueries = queries

                yield {
                    "stage": "query_decomposition",
                    "message": (
                        f"Searching {len(subqueries)} "
                        "focused subquestions..."
                    ),
                }

                batch_results = self.rag.retrieve_batch(
                    subqueries
                )

                additional_searches = len(subqueries)

                for retrieved in batch_results:

                    new_chunks = self.merge_chunks(
                        new_chunks,
                        retrieved,
                    )

            # 5. Merge and reassess evidence.

            if additional_searches > 0:

                retry_count = 1

                merged_chunks = self.merge_chunks(
                    chunks,
                    new_chunks,
                )

                if len(merged_chunks) > len(chunks):

                    yield {
                        "stage": "evidence_reassessment",
                        "message": (
                            "Reassessing recovered "
                            "document evidence..."
                        ),
                    }

                    new_evaluation = self.evaluator.evaluate(
                        question,
                        merged_chunks,
                    )

                    status_rank = {
                        "unknown": -1,
                        "insufficient": 0,
                        "partial": 1,
                        "sufficient": 2,
                    }

                    if (
                        status_rank.get(
                            new_evaluation["status"],
                            -1,
                        )
                        >= status_rank.get(
                            evaluation["status"],
                            -1,
                        )
                    ):

                        chunks = merged_chunks
                        evaluation = new_evaluation

        # 6. Prepare retrieval diagnostics.

        retrieval_metadata = {
            "initial_evidence_status": initial_status,
            "final_evidence_status": evaluation["status"],
            "evidence_reason": evaluation["reason"],
            "supporting_chunks": evaluation[
                "supporting_chunks"
            ],
            "initial_retrieved_chunks": initial_count,
            "final_retrieved_chunks": len(chunks),
            "retry_count": retry_count,
            "additional_searches": additional_searches,
            "recovery_strategy": recovery_strategy,
            "rewritten_query": rewritten_query,
            "subqueries": subqueries,
        }

        # 7. Prepare the answer without generating it.

        if evaluation["status"] in {
            "sufficient",
            "partial",
        }:

            prepared = self.rag.prepare_answer(
                question=question,
                retrieved_chunks=chunks,
            )

            prefix = (
                self.PARTIAL_PREFIX
                if evaluation["status"] == "partial"
                else ""
            )

        else:

            prepared = {
                "prompt": None,
                "fallback_answer": self.INSUFFICIENT_ANSWER,
                "sources": [],
                "retrieved_chunks": len(chunks),
            }

            prefix = ""

        prepared["prefix"] = prefix

        prepared["retrieval_metadata"] = (
            retrieval_metadata
        )

        yield {
            "stage": "evidence_ready",
            "message": (
                "Evidence assessment complete: "
                f"{evaluation['status']}."
            ),
        }

        return prepared

    def prepare(
        self,
        question: str,
        allow_empty_recovery: bool = True,
    ) -> dict:
        """Consume preparation events for non-streaming requests."""

        with closing(
            self.prepare_evidence(
                question=question,
                allow_empty_recovery=allow_empty_recovery,
            )
        ) as preparation:

            while True:

                try:

                    next(preparation)

                except StopIteration as completed:

                    return completed.value

    def generate_prepared_answer(
        self,
        prepared: dict,
    ) -> dict:
        """Generate a complete adaptive answer."""

        if prepared["prompt"] is None:

            answer = prepared["fallback_answer"]

        else:

            answer = self.rag.gemini_service.generate_response(
                prepared["prompt"]
            )

        return {
            "answer": prepared["prefix"] + answer,
            "sources": prepared["sources"],
            "retrieved_chunks": prepared["retrieved_chunks"],
            "retrieval_metadata": prepared[
                "retrieval_metadata"
            ],
        }

    def stream_prepared_answer(
        self,
        prepared: dict,
    ) -> Iterator[str]:
        """Stream an adaptive answer from prepared evidence."""

        if prepared["prefix"]:

            yield prepared["prefix"]

        with closing(
            self.rag.stream_prepared_answer(prepared)
        ) as stream:

            yield from stream

    def run(
        self,
        question: str,
        allow_empty_recovery: bool = True,
    ) -> dict:
        """Execute the existing non-streaming adaptive workflow."""

        prepared = self.prepare(
            question=question,
            allow_empty_recovery=allow_empty_recovery,
        )

        return self.generate_prepared_answer(
            prepared
        )
