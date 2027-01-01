#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Parallel execution scheduler for concurrent media downloads."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import threading


class DownloadScheduler:
    """Thread-pool scheduler coordinating parallel download tasks.

    When ``concurrency <= 1`` or only a single task is queued, tasks run
    synchronously on the caller thread with zero thread-pool overhead.
    """

    def __init__(self, concurrency=4):
        self.concurrency = max(1, int(concurrency))
        self.output_lock = threading.Lock()

    def run_tasks(self, tasks, worker_fn):
        """Execute ``worker_fn(task)`` for all tasks and return ordered results.

        Each result preserves the order of ``tasks``. Exceptions raised by a
        worker are propagated to the caller only if ``worker_fn`` does not
        catch them.
        """
        task_list = list(tasks)
        if not task_list:
            return []

        if self.concurrency <= 1 or len(task_list) == 1:
            return [worker_fn(task) for task in task_list]

        results = [None] * len(task_list)
        max_workers = min(self.concurrency, len(task_list))
        with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="fantiadl-dl") as executor:
            future_to_idx = {
                executor.submit(worker_fn, task): idx
                for idx, task in enumerate(task_list)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                results[idx] = future.result()
        return results
