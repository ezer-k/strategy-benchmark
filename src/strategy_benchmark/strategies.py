"""Strategies receive only the question and a metered inference function."""
from concurrent.futures import ThreadPoolExecutor


def single(model):
    def answer(prompt, infer):
        return infer(model, prompt)

    return answer


def layered_moa(proposers, aggregator):
    """Two parallel proposal rounds followed by a single synthesis."""
    def answer(prompt, infer):
        references = None
        with ThreadPoolExecutor(max_workers=len(proposers)) as pool:
            for layer in range(2):
                jobs = [
                    pool.submit(infer, model, prompt, system_prompt=references,
                                temperature=0.7, seed=43 + layer * len(proposers) + i)
                    for i, model in enumerate(proposers)
                ]
                drafts = [job.result() for job in jobs]
                references = (
                    "Review these drafts critically. Check them against the original "
                    "question and give your own answer in the requested format.\n"
                    + "\n".join(f"Draft {i}: {text}" for i, text in enumerate(drafts, 1))
                )
        return infer(aggregator, prompt, system_prompt=references)

    return answer
