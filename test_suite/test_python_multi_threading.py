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

import ast
import gc
import io
import random
import sys
import sysconfig
import threading
import time
import typing
import unittest
from collections.abc import Callable, MutableMapping, MutableSequence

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


def randRange(n: int) -> tuple[int, int]:
    a = random.randint(0, n)
    b = random.randint(0, n)
    return (a, b) if a < b else (b, a)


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


class TestSequence(unittest.TestCase):
    def _testAppendAndPop(self, seq: MutableSequence[float]) -> None:
        popped: list[float] = []
        numProducers = NUM_THREADS // 2
        isProducing = [True] * numProducers
        size = 1000

        def func(index: int) -> None:
            isProducer = index < numProducers
            if isProducer:
                try:
                    for i in range(size):
                        seq.append(i)
                finally:
                    isProducing.pop()
            else:
                while isProducing or seq:
                    try:
                        popped.append(seq.pop())
                    except IndexError:
                        pass

        runInThreads(func)
        self.assertEqual(len(popped), size * numProducers)
        popped.sort()
        for i in range(size):
            chunk = popped[i * numProducers : (i + 1) * numProducers]
            self.assertEqual(len(chunk), numProducers)
            self.assertTrue(all(x == i for x in chunk))

    def _testSlicesAndThings(
        self, seq: MutableSequence[float], *, isList: bool
    ) -> None:
        numProducers = NUM_THREADS - 4
        assert numProducers >= 1
        isProducing = [True] * numProducers
        size = 100
        n = 1000

        def func(index: int) -> None:
            if index == 0:  # slice getter
                while isProducing:
                    a, b = randRange(size)
                    s = seq[a:b]
                    self.assertEqual(s, list(range(a, b)))
            elif index == 1:  # repr
                while isProducing:
                    s = ast.literal_eval(repr(seq))
                    self.assertEqual(s, list(range(size)))
            elif index == 2:  # contains
                while isProducing:
                    i = random.randint(-size, size - 1)
                    self.assertEqual(i in seq, i >= 0)
            elif index == 3:  # iterating
                while isProducing:
                    try:
                        count = 0
                        for i, x in enumerate(seq):
                            self.assertEqual(i, x)
                            count += 1
                        self.assertEqual(count, size)
                    except RuntimeError:  # this is expected for std::list
                        if not isList:
                            raise
            else:
                # slice setter
                # the end result is always seq == range(100) but internally seq[a:b]
                # is first removed and then inserted again
                try:
                    for i in range(n):
                        a, b = randRange(size)
                        seq[a:b] = range(a, b)
                finally:
                    isProducing.pop()

        seq[:] = range(size)
        runInThreads(func)

    def testWritableVector(self) -> None:
        bar = embedding.Bar()
        seq = bar.writeableVector
        assert isinstance(seq, MutableSequence)
        self._testAppendAndPop(seq)
        self._testSlicesAndThings(seq, isList=False)

    def testWritableList(self) -> None:
        bar = embedding.Bar()
        seq = bar.writeableList
        assert isinstance(seq, MutableSequence)
        self._testAppendAndPop(seq)
        self._testSlicesAndThings(seq, isList=True)

    def testTwoContainers(self) -> None:
        n = 3

        def func(index: int) -> None:
            a = typing.cast(MutableSequence[float], seq1)
            b = typing.cast(MutableSequence[float], seq2)
            idx = index % 4
            if idx == 0:
                for _ in range(n):
                    a += b
            elif idx == 2:
                for _ in range(n):
                    b += a
            elif idx == 3:
                for _ in range(n):
                    a[:0] = b
            else:
                for _ in range(n):
                    b[:0] = a

        for _ in range(30):
            bar1 = embedding.Bar()
            seq1 = bar1.writeableVector
            assert isinstance(seq1, MutableSequence)
            seq1[:] = [42, 43]
            bar2 = embedding.Bar()
            seq2 = bar2.writeableVector
            assert isinstance(seq2, MutableSequence)
            seq2[:] = [10, 11, 12]

            runInThreads(func)

            for seq in (seq1, seq2):
                it = iter(seq)
                for x in it:
                    if x == 42:
                        self.assertEqual(next(it), 43)
                    elif x == 10:
                        self.assertEqual(next(it), 11)
                        self.assertEqual(next(it), 12)
                    else:
                        self.fail(f"unexpected value {x}")


class TestMap(unittest.TestCase):
    def _testMap(self, mapping: MutableMapping[str, str]) -> None:
        n = 100

        def func(index: int) -> None:
            for _ in range(5):
                for i in range(n):
                    x = f"{i}:{index}"
                    mapping[x] = x
                for i in range(n):
                    x = f"{i}:{index}"
                    assert mapping[x] == x
                try:
                    for k, v in mapping.items():
                        assert k == v
                except RuntimeError:
                    pass  # this is expected to happen
                for i in range(n):
                    x = f"{i}:{index}"
                    del mapping[x]

        mapping.clear()
        runInThreads(func)
        self.assertFalse(mapping)

    def testMap(self) -> None:
        bar = embedding.Bar()
        mapping = bar.writeableMap
        assert isinstance(mapping, MutableMapping)
        self._testMap(mapping)

    def testVectorMap(self) -> None:
        bar = embedding.Bar()
        mapping = bar.writeableVectorMap
        assert isinstance(mapping, MutableMapping)
        self._testMap(mapping)


class TestMultiCallback(unittest.TestCase):
    def testMultiCallback(self) -> None:
        a = embedding.TestCallback()
        cb = a.callback1
        cb.reset()  # type: ignore[attr-defined]

        seen: list[list[int]] = [[] for _ in range(NUM_THREADS)]
        isProducing = [True]

        def func(index: int) -> None:
            if index == 0:
                try:
                    for i in range(N):
                        cb.add(lambda x, i=i: seen[x].append(i))  # type: ignore[attr-defined]
                finally:
                    isProducing.pop()
            elif index == 1:
                while isProducing:
                    cb.reset()  # type: ignore[attr-defined]
            else:
                while isProducing:
                    cb(index)
                    if s := seen[index]:
                        self.assertTrue(
                            all(x == s[0] + i for i, x in enumerate(s[1:], start=1))
                        )
                        s[:] = []

        runInThreads(func)


class TestFastSequence(unittest.TestCase):
    def testRgba(self) -> None:
        channels = [0.0, 0.0, 0.0, 0.0]
        bar = embedding.Bar()

        numProducers = NUM_THREADS // 2
        isProducing = [True] * numProducers

        def func(index: int) -> None:
            if index < numProducers:
                try:
                    for i in range(N):
                        x = float(index * N + i)
                        if i % 2 == 0:
                            channels[:] = [x, x, x]
                        else:
                            channels[:] = [x, x, x, x]
                finally:
                    isProducing.pop()
            else:
                while isProducing:
                    r, g, b, a = bar.rgba(channels)  # type: ignore[arg-type]
                    self.assertEqual(g, r)
                    self.assertEqual(b, r)
                    self.assertIn(a, (r, 1.0))

        runInThreads(func)


class TestStreams(unittest.TestCase):
    @unittest.skipIf(
        sys.version_info[:2] == (3, 14) and isFreeThreadedBuild(),
        "The window is not fully closed on 3.14t",
    )
    def testStdOutSwap(self) -> None:

        class Writer(io.TextIOBase):
            def __init__(self, buffer: list[str]):
                self.buffer = buffer

            def write(self, s: str) -> int:
                self.buffer.append(s)
                return len(s)

        size = 100
        written: list[str] = []
        isWriting = [True]

        def func(index: int) -> None:
            if index == 0:
                # single threaded writer (C++ streams are not thread safe)
                try:
                    for i in range(size):
                        embedding.writeStdout(f"line {i}\n")
                finally:
                    isWriting.pop()
            else:
                while isWriting:
                    sys.stdout = Writer(written)
                    time.sleep(0)  # yield the GIL, so the writer isn't starved

        oldStdOut = sys.stdout
        try:
            sys.stdout = Writer(written)
            runInThreads(func)
            self.assertListEqual(written, [f"line {i}\n" for i in range(size)])
        finally:
            sys.stdout = oldStdOut


test = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
testRunner = unittest.TextTestRunner(verbosity=2)
result = testRunner.run(test)
assert result.wasSuccessful()
