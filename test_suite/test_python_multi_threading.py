# *** BEGIN LICENSE INFORMATION ***
#
# The contents of this file are subject to the Common Public Attribution License
# Version 1.0 (the "License"); you may not use this file except in compliance with
# the License. You may obtain a copy of the License at
# https://lass.cocamware.com/cpal-license. The License is based on the
# Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to cover
# use of software over a computer network and provide for limited attribution for
# the Original Developer. In addition, Exhibit A has been modified to be consistent
# with Exhibit B.
#
# Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
# WARRANTY OF ANY KIND, either express or implied. See the License for the specific
# language governing rights and limitations under the License.
#
# The Original Code is LASS - Library of Assembled Shared Sources.
#
# The Initial Developer of the Original Code is Bram de Greve and Tom De Muer.
# The Original Developer is the Initial Developer.
#
# All portions of the code written by the Initial Developer are:
# Copyright (C) 2026 the Initial Developer.
# All Rights Reserved.
#
# Contributor(s):
#
# Alternatively, the contents of this file may be used under the terms of the
# GNU General Public License Version 2 or later (the GPL), in which case the
# provisions of GPL are applicable instead of those above.  If you wish to allow use
# of your version of this file only under the terms of the GPL and not to allow
# others to use your version of this file under the CPAL, indicate your decision by
# deleting the provisions above and replace them with the notice and other
# provisions required by the GPL License. If you do not delete the provisions above,
# a recipient may use your version of this file under either the CPAL or the GPL.
#
# *** END LICENSE INFORMATION ***

from __future__ import annotations

import gc
import sys
import sysconfig
import threading
import unittest
from collections.abc import Callable

import embedding

NUM_THREADS = 8
N = 10_000
BATCH_SIZE = 200


def isFreeThreadedBuild() -> bool:
    return bool(sysconfig.get_config_var("Py_GIL_DISABLED"))


def getRefCount(obj: object) -> int:
    gc.collect()  # merge per-thread type refcounts on free-threaded builds
    return sys.getrefcount(obj)


def runInThreads(func: Callable[[int], None], numThreads: int = NUM_THREADS) -> None:
    barrier = threading.Barrier(numThreads)
    errors: list[BaseException] = []

    def wrapper(index: int) -> None:
        try:
            barrier.wait()  # maximize overlap
            func(index)
        except BaseException as err:  # noqa: BLE001
            errors.append(err)

    threads = [
        threading.Thread(target=wrapper, args=(index,)) for index in range(numThreads)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        raise errors[0]


class TestGIL(unittest.TestCase):
    def testGilStaysDisabled(self) -> None:
        if sys.version_info >= (3, 13):
            self.assertEqual(not sys._is_gil_enabled(), isFreeThreadedBuild())
        else:
            self.assertFalse(isFreeThreadedBuild())


class TestCallbacksFromCpp(unittest.TestCase):
    def testCallbacksFromCpp(self) -> None:
        thread_ids: set[int] = set()

        def func(i: int) -> int:
            thread_ids.add(threading.get_ident())
            return 2 * i

        self.assertTrue(embedding.testFunctionMultiThreaded(func, NUM_THREADS, 100))
        self.assertEqual(len(thread_ids), NUM_THREADS)

    def testCallbacksWithException(self) -> None:
        def func(i: int) -> int:
            if i == 5:
                raise ValueError("blah")
            return 2 * i

        with self.assertRaises(ValueError):
            embedding.testFunctionMultiThreaded(func, NUM_THREADS, 100)


class TestPyObjectPlusChurn(unittest.TestCase):
    def testTypeRefCounts(self) -> None:
        # each object references the Bar type, no references should leak

        def func(_: int) -> None:
            for i in range(N):
                b = embedding.Bar()
                b.myInt = i
                del b

        refsBarType = getRefCount(embedding.Bar)
        runInThreads(func)
        self.assertEqual(getRefCount(embedding.Bar), refsBarType)

    def testHandoff(self) -> None:
        # Make objects in batches and hand them off to another thread to destroy

        slots: list[list[embedding.Bar] | None] = [None] * NUM_THREADS
        destroyedElsewhere = [0] * NUM_THREADS
        barrier = threading.Barrier(NUM_THREADS, timeout=30)

        def func(index: int) -> None:
            for _ in range(N // BATCH_SIZE):
                # produce a batch for your neighbour
                batch = [embedding.Bar() for _ in range(BATCH_SIZE)]
                for i, b in enumerate(batch):
                    b.myInt = i
                slots[index] = batch
                del batch
                del b
                barrier.wait()
                # receive a batch from your neighbour
                neighbour = (index + 1) % NUM_THREADS
                other = slots[neighbour] or []
                slots[neighbour] = None
                self.assertTrue(all(b.myInt == i for i, b in enumerate(other)))
                destroyedElsewhere[index] += len(other)
                del other
                barrier.wait()

        refsBarType = getRefCount(embedding.Bar)
        runInThreads(func)
        self.assertTrue(all(d == N for d in destroyedElsewhere))
        self.assertEqual(getRefCount(embedding.Bar), refsBarType)


class TestShadowObjectChurn(unittest.TestCase):
    def testShadowTypeRefCounts(self) -> None:
        # have NUM_THREADS containers all pointing to same C++ Eggs objects
        # getting them back to Python will create/destroy/recreate shadow wrappers
        # and different threads will create them for same objects concurrently.
        size = 20  # small batch size to increase the collision
        items = [embedding.Eggs(i) for i in range(size)]
        boxes = [
            embedding.ShadowedIteratorContainer.make(items) for _ in range(NUM_THREADS)
        ]
        del items

        def func(index: int) -> None:
            box = boxes[index]
            for _ in range(N // size):
                for i, b in enumerate(box):
                    assert isinstance(b, embedding.Eggs)
                    self.assertEqual(b.number, i)

        refsEggsType = getRefCount(embedding.Eggs)
        runInThreads(func)
        self.assertEqual(getRefCount(embedding.Eggs), refsEggsType)

    def testSameWrappers(self) -> None:
        # Test that all threads create the same wrapper if they are being held
        items = [embedding.Eggs(i) for i in range(BATCH_SIZE)]
        boxes = [
            embedding.ShadowedIteratorContainer.make(items) for _ in range(NUM_THREADS)
        ]
        del items
        wrappers: list[list[embedding.Spam]] = []

        def func(index: int) -> None:
            box = boxes[index]
            wrappers[index] = list(box)

        refsEggsType = getRefCount(embedding.Eggs)
        for _ in range(N // BATCH_SIZE):
            wrappers = [[] for _ in range(NUM_THREADS)]
            runInThreads(func)
            self.assertTrue(all(len(ws) == BATCH_SIZE for ws in wrappers))
            self.assertTrue(
                all(all(w is ws[0] for w in ws[1:]) for ws in zip(*wrappers))
            )
        wrappers = []
        self.assertEqual(getRefCount(embedding.Eggs), refsEggsType)


test = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
testRunner = unittest.TextTestRunner(verbosity=2)
result = testRunner.run(test)
assert result.wasSuccessful()
