
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.vector_store import VectorStore


EXPECTED_DOCUMENTS = {
    "ai_fundamentals": "8ecac3e510054b689095c7d56fdc11e6",
    "ml_fundamentals": "91c65693e815461aa587f3c7fe916bc5"
}


TEST_QUESTIONS = [
    {
        "question": "What is Artificial Intelligence?",
        "expected": ["ai_fundamentals"]
    },
    {
        "question": "What is Machine Learning?",
        "expected": ["ai_fundamentals", "ml_fundamentals"]
    },
    {
        "question": "How does Deep Learning work?",
        "expected": ["ai_fundamentals"]
    },
    {
        "question": "What is Natural Language Processing?",
        "expected": ["ai_fundamentals"]
    },
    {
        "question": "What is Computer Vision?",
        "expected": ["ai_fundamentals"]
    },
    {
        "question": "What does Retrieval-Augmented Generation combine?",
        "expected": ["ai_fundamentals"]
    },
    {
        "question": "What is supervised learning?",
        "expected": ["ml_fundamentals"]
    },
    {
        "question": "How does unsupervised learning differ from supervised learning?",
        "expected": ["ml_fundamentals"]
    },
    {
        "question": "How does reinforcement learning work?",
        "expected": ["ml_fundamentals"]
    },
    {
        "question": "What is the difference between classification and regression?",
        "expected": ["ml_fundamentals"]
    },
    {
        "question": "What is overfitting in machine learning?",
        "expected": ["ml_fundamentals"]
    },
    {
        "question": "What is the purpose of cross-validation?",
        "expected": ["ml_fundamentals"]
    }
]


def evaluate_mode(embedding_service, vector_store, unique_documents):

    hit_at_3 = 0
    hit_at_1 = 0
    reciprocal_rank_total = 0

    mode_name = "UNIQUE DOCUMENTS" if unique_documents else "STANDARD"

    print(f"\n===== {mode_name} RETRIEVAL =====\n")

    for index, test in enumerate(TEST_QUESTIONS, start=1):

        question = test["question"]

        expected_ids = [
            EXPECTED_DOCUMENTS[name]
            for name in test["expected"]
        ]

        query_embedding = embedding_service.generate_query_embedding(
            question
        )

        results = vector_store.search(
            query_embedding=query_embedding,
            top_k=3,
            max_distance=0.35,
            unique_documents=unique_documents
        )

        matching_ranks = [
            rank
            for rank, result in enumerate(results, start=1)
            if result["metadata"]["document_id"] in expected_ids
        ]

        if matching_ranks:

            rank = matching_ranks[0]

            hit_at_3 += 1
            reciprocal_rank_total += 1 / rank

            if rank == 1:
                hit_at_1 += 1

            status = f"PASS (Rank {rank})"

        else:
            status = "FAIL"

        print(f"Test {index}: {status}")
        print(f"Question: {question}")

        for rank, result in enumerate(results, start=1):

            print(
                f"  Rank {rank}: {result['metadata']['source']} | "
                f"Chunk: {result['metadata']['chunk_index']} | "
                f"Distance: {result['distance']:.4f}"
            )

        print()

    total = len(TEST_QUESTIONS)

    hit_rate = (hit_at_3 / total) * 100
    top_1_accuracy = (hit_at_1 / total) * 100
    mrr = reciprocal_rank_total / total

    print(f"===== {mode_name} SUMMARY =====")
    print(f"Total questions: {total}")
    print(f"Hit Rate @ 3: {hit_rate:.2f}%")
    print(f"Top-1 Accuracy: {top_1_accuracy:.2f}%")
    print(f"Mean Reciprocal Rank: {mrr:.4f}")


def evaluate_retrieval():

    embedding_service = EmbeddingService()
    vector_store = VectorStore()

    evaluate_mode(
        embedding_service,
        vector_store,
        unique_documents=False
    )

    evaluate_mode(
        embedding_service,
        vector_store,
        unique_documents=True
    )


if __name__ == "__main__":
    evaluate_retrieval()
