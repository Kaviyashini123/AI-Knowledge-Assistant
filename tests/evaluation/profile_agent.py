import time
import traceback

from unittest.mock import patch

from backend.app.agents.agent_router import AgentRouter
from backend.app.services.gemini_service import GeminiService
from backend.app.services.embedding_service import EmbeddingService


def profile_question(question):

    timings = []

    original_generate = GeminiService.generate_response
    original_embed = EmbeddingService.generate_query_embeddings

    def timed_generate(self, prompt, *args, **kwargs):

        start = time.perf_counter()

        try:
            return original_generate(
                self, prompt, *args, **kwargs
            )
        finally:
            timings.append({
                "component": "Gemini generation",
                "seconds": time.perf_counter() - start
            })

    def timed_embed(self, texts, *args, **kwargs):

        start = time.perf_counter()

        try:
            return original_embed(
                self, texts, *args, **kwargs
            )
        finally:
            timings.append({
                "component": "Query embedding",
                "seconds": time.perf_counter() - start
            })

    print("\n" + "=" * 60)
    print("QUESTION:", question)
    print("=" * 60)

    start = time.perf_counter()

    try:

        with patch.object(
            GeminiService,
            "generate_response",
            timed_generate
        ), patch.object(
            EmbeddingService,
            "generate_query_embeddings",
            timed_embed
        ):

            result = AgentRouter().run(question)

        total = time.perf_counter() - start

        print("STATUS: SUCCESS")

        print(
            "Tool:",
            result["agent_metadata"]["tool_used"]
        )

    except Exception:

        total = time.perf_counter() - start

        print("STATUS: FAILED")
        traceback.print_exc()

    print("\nCOMPONENT TIMINGS")

    generation_time = 0
    embedding_time = 0
    generation_calls = 0
    embedding_calls = 0

    for index, item in enumerate(timings, start=1):

        print(
            f"{index}. {item['component']}: "
            f"{item['seconds']:.3f}s"
        )

        if item["component"] == "Gemini generation":

            generation_time += item["seconds"]
            generation_calls += 1

        else:

            embedding_time += item["seconds"]
            embedding_calls += 1

    other_time = max(
        0,
        total - generation_time - embedding_time
    )

    print("\nSUMMARY")

    print(f"Generation calls: {generation_calls}")
    print(f"Embedding service calls: {embedding_calls}")
    print(f"Generation time: {generation_time:.3f}s")
    print(f"Embedding time: {embedding_time:.3f}s")
    print(f"Other processing: {other_time:.3f}s")
    print(f"Total time: {total:.3f}s")


if __name__ == "__main__":

    questions = [
        "Hello!",
        "What is the capital of Japan?",
        "What is Python?",
        "What is machine learning?",
        (
            "According to my uploaded documents, "
            "what is overfitting?"
        ),
        (
            "According to my uploaded documents, "
            "explain supervised learning and identify "
            "who invented it and in which year."
        )
    ]

    print("===== NEXUS AI PERFORMANCE PROFILER =====")

    for question in questions:

        profile_question(question)

        time.sleep(3)