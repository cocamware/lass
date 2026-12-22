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
# Copyright (C) 2022-2026 the Initial Developer.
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

import cmath
import datetime
import enum
import errno
import gc
import inspect
import io
import math
import os
import struct
import sys
import unittest
from collections.abc import (
    Callable,
    Iterator,
    Mapping,
    MutableMapping,
    MutableSequence,
    Sequence,
)
from contextlib import redirect_stdout
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    if sys.version_info < (3, 11):
        from typing_extensions import Self, assert_type
    else:
        from typing import Self, assert_type

import embedding

import _lass  # type: ignore[import-not-found] # isort: skip

print(sys.version)


POINTER_SIZE = struct.calcsize("P")  # size of a pointer in bytes


class TestModuleFunctions(unittest.TestCase):
    def testStdFunctions(self) -> None:
        self.assertEqual(embedding.adderStdFunction(2, 3), 5)

    def testLambdaFunctions(self) -> None:
        self.assertEqual(embedding.adderLambda(2, 3), 5)
        self.assertEqual(embedding.multiplierLambda(2, 3), 6)

    def testCallback(self) -> None:
        self.assertEqual(embedding.adderCallback(2, 3), 5)


class TestInternalLassModule(unittest.TestCase):
    def testInternalLassModule(self) -> None:
        self.assertEqual(_lass.__name__, "_lass")
        self.assertIn("_lass", sys.modules)
        self.assertIs(_lass, sys.modules["_lass"])
        self.assertEqual(_lass.PyObjectPlus.__module__, "_lass")
        self.assertEqual(_lass.Map.__module__, "_lass")
        self.assertTrue(issubclass(_lass.Map, MutableMapping))
        self.assertEqual(_lass.Sequence.__module__, "_lass")
        self.assertTrue(issubclass(_lass.Sequence, MutableSequence))
        self.assertEqual(_lass.PyIteratorRange.__module__, "_lass")
        self.assertTrue(issubclass(_lass.PyIteratorRange, Iterator))
        self.assertEqual(_lass.MultiCallback.__module__, "_lass")
        self.assertTrue(issubclass(_lass.MultiCallback, Callable))  # type: ignore[arg-type]
        self.assertEqual(_lass.Function.__module__, "_lass")
        self.assertTrue(issubclass(_lass.Function, Callable))  # type: ignore[arg-type]


class TestReimport(unittest.TestCase):
    """
    Tests what happens if a module truely gets reimported
    """

    def testReimport1(self) -> None:
        # isort: off
        import embedding as embedding2

        self.assertIs(embedding2, embedding)
        del embedding2
        import embedding as embedding2

        self.assertIs(embedding2, embedding)

    def testReimport2(self) -> None:
        # isort: off
        import embedding as embedding2

        self.assertIs(embedding2, embedding)
        del embedding2
        del sys.modules["embedding"]
        import embedding as embedding2

        self.assertIs(embedding2, embedding)


class TestDerived(unittest.TestCase):
    def testDerived(self) -> None:
        e = embedding.Bar()
        self.assertIsInstance(e, embedding.Bar)
        self.assertEqual(e.aMoreComplexFunction(1, 2), 3)
        d = embedding.DerivedBar()
        self.assertIsInstance(d, embedding.DerivedBar)
        self.assertEqual(d.aMoreComplexFunction(1, 2), 2)


class TestPyCObject(unittest.TestCase):
    def testNone(self) -> None:
        self.assertEqual(embedding.makeNullPointer(), None)
        self.assertTrue(embedding.testNullPointer(embedding.makeNullPointer()))

    def testPyCObject(self) -> None:
        self.assertTrue(
            str(type(embedding.makeSomePointer()))
            in ("<type 'PyCObject'>", "<class 'PyCObject'>", "<class 'PyCapsule'>")
        )
        self.assertTrue(embedding.testSomePointer(embedding.makeSomePointer()))


class TestConstMap(unittest.TestCase):
    def _testConstMap(self, mapping: Mapping[str, str]) -> None:
        self.assertIsInstance(mapping, _lass.Map)
        self.assertEqual(len(mapping), 1)
        self.assertIn("spam", mapping)
        self.assertNotIn("foo", mapping)
        self.assertNotIn(123, mapping)
        self.assertEqual(mapping["spam"], "spam spam spam")
        self.assertListEqual(list(mapping.keys()), ["spam"])
        self.assertListEqual(list(mapping.values()), ["spam spam spam"])
        self.assertListEqual(list(mapping.items()), [("spam", "spam spam spam")])
        with self.assertRaises(TypeError):
            mapping["foo"] = "bar"  # type: ignore[index]
        with self.assertRaises(KeyError):
            _ = mapping["foo"]
        with self.assertRaises(KeyError):
            _ = mapping[123]  # type: ignore[index]
        self.assertEqual(mapping.get("foo"), None)
        self.assertEqual(mapping.get("foo", "bar"), "bar")
        with self.assertRaises(TypeError):
            mapping.clear()  # type: ignore[attr-defined]
        copy = mapping.copy()  # type: ignore[attr-defined]
        copy["foo"] = "bar"

    def testConstMap(self) -> None:
        bar = embedding.Bar()

        # constMap is a const view of writableMap, load some data first
        bar.writeableMap.clear()  # type: ignore[union-attr]
        bar.writeableMap["spam"] = "spam spam spam"  # type: ignore[index]

        assert bar.constMap is not None
        self._testConstMap(bar.constMap)
        bar.testConstMap(bar.constMap)


class TestMap(unittest.TestCase):
    def _testMap(
        self, mapping: MutableMapping[str, str], refmap: MutableMapping[str, str]
    ) -> None:
        self.assertIsInstance(mapping, _lass.Map)
        mapping["test"] = "ok"
        with self.assertRaises(TypeError):
            mapping["test"] = 123  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            mapping[123] = "ok"  # type: ignore[index]
        self.assertEqual(refmap["test"], "ok")
        self.assertIn("test", refmap)
        mapping["test"] = "replaced"
        self.assertEqual(refmap["test"], "replaced")
        del mapping["test"]
        self.assertNotIn("test", refmap)
        with self.assertRaises(KeyError):
            del mapping["notakey"]
        with self.assertRaises(KeyError):
            del mapping[123]  # type: ignore[arg-type]
        mapping.clear()
        mapping["A"] = "a"
        self.assertEqual(repr(mapping), "{'A': 'a'}")
        mapping["B"] = "b"
        mapping["C"] = "c"
        self.assertEqual(len(refmap), 3)
        for a, b in zip(mapping, refmap.keys()):
            self.assertEqual(a, b)
        for a, b, (c, d) in zip(mapping.keys(), mapping.values(), mapping.items()):
            self.assertEqual(a, c)
            self.assertEqual(b, d)

    def _testMapIteratorInvalidation(self, mapping: MutableMapping[str, str]) -> None:
        mapping.clear()
        mapping["A"] = "a"
        mapping["B"] = "b"
        # inserting a key should raise
        it = iter(mapping.keys())
        _ = next(it)
        mapping["Z"] = "z"
        with self.assertRaises(RuntimeError):
            _ = next(it)
        # except if you've already finished iterating ...
        it2 = iter(mapping)
        self.assertEqual(list(it2), ["A", "B", "Z"])
        mapping["Y"] = "y"
        with self.assertRaises(StopIteration):
            _ = next(it2)
        # assigning to an existing key should not raise
        it3 = iter(mapping)
        _ = next(it3)
        mapping["A"] = "aa"
        _ = next(it3)
        # deleting a key should raise
        it4 = iter(mapping.values())
        _ = next(it4)
        del mapping["Z"]
        with self.assertRaises(RuntimeError):
            _ = next(it4)
        # clearing a map should raise
        it5 = iter(mapping.items())
        _ = next(it5)
        mapping.clear()
        with self.assertRaises(RuntimeError):
            _ = next(it5)

    def testMap(self) -> None:
        bar = embedding.Bar()
        self.assertIsInstance(bar.writeableMap, Mapping)
        self.assertIsInstance(bar.writeableMap, MutableMapping)
        assert bar.writeableMap is not None
        self._testMap(bar.writeableMap, bar.writeableMap)  # type: ignore[arg-type]
        self._testMapIteratorInvalidation(bar.writeableMap)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            bar.writeableMap = 123  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            bar.writeableMap = {1: 2, 3: 4}  # type: ignore[dict-item]
        with self.assertRaises(TypeError):
            bar.writeableMap = ["123"]  # type: ignore[assignment]
        assert bar.writeableMap is not None
        bar.testConstMap(bar.writeableMap)

    def testVectorMap(self) -> None:
        bar = embedding.Bar()
        self.assertIsInstance(bar.writeableVectorMap, Mapping)
        self.assertIsInstance(bar.writeableVectorMap, MutableMapping)
        assert bar.writeableVectorMap is not None
        self._testMap(bar.writeableVectorMap, bar.writeableVectorMap)  # type: ignore[arg-type]
        self._testMapIteratorInvalidation(bar.writeableVectorMap)  # type: ignore[arg-type]

    def testFromLyingMap(self) -> None:
        """test that passing a map does not require its length"""

        class LyingMapping(Mapping[str, str]):
            def __init__(self) -> None:
                self._dict = {"a": "x", "b": "y"}

            def __getitem__(self, key: str) -> str:
                return self._dict[key]

            def __iter__(self) -> Iterator[str]:
                return iter(self._dict)

            def __len__(self) -> int:
                return 5

        bar = embedding.Bar()
        bar.writeableMap = LyingMapping()
        self.assertIsInstance(bar.writeableMap, _lass.Map)
        self.assertDictEqual(dict(bar.writeableMap), {"a": "x", "b": "y"})


class TestSequence(unittest.TestCase):
    def _testClear(self, seq: MutableSequence[float], refseq: Sequence[float]) -> None:
        seq.clear()
        self.assertEqual(len(refseq), 0)

    def _testReserve(self, seq: MutableSequence[float]) -> None:
        with self.assertRaises(TypeError):
            seq.reserve("123")  # type: ignore[attr-defined]
        try:
            seq.reserve(5)  # type: ignore[attr-defined]
        except Exception as err:  # ruff: ignore[BLE001]
            self.fail(f"seq.reserve raised exception: {err!s}")

    def _testAppend(self, seq: MutableSequence[float], refseq: Sequence[float]) -> None:
        for i in range(10):
            seq.append(i)
        self.assertEqual(len(refseq), 10)
        for i in range(10):
            self.assertEqual(refseq[i], i)
        with self.assertRaises(TypeError):
            seq.append("123")  # type: ignore[arg-type]

    def _testRepr(self, seq: MutableSequence[float]) -> None:
        self.assertEqual(
            repr(seq), "[0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]"
        )

    def _testPop(self, seq: MutableSequence[float], refseq: Sequence[float]) -> None:
        self.assertEqual(seq.pop(), 9)
        self.assertEqual(len(refseq), 9)
        for i in range(5):
            self.assertEqual(seq.pop(3), 3 + i)
        with self.assertRaises(IndexError):
            seq.pop(10)
        self.assertEqual(len(refseq), 4)
        for a, b in zip(refseq, [0, 1, 2, 8]):
            self.assertEqual(a, b)

    def _testSetItem(
        self, seq: MutableSequence[float], refseq: Sequence[float]
    ) -> None:
        seq[3] = 5
        self.assertEqual(refseq[3], 5)
        with self.assertRaises(TypeError):
            seq[3] = "foo"  # type: ignore[call-overload]
        seq.append(2)
        del seq[len(seq) - 1]
        seq.append(2)
        del seq[-1]

    def _testContains(self, seq: Sequence[float]) -> None:
        self.assertIn(5, seq)
        self.assertNotIn(-123456, seq)
        self.assertNotIn("123", seq)

    def _testGetItem(self, seq: Sequence[float]) -> None:
        with self.assertRaises(IndexError):
            seq[len(seq)]  # Index beyond end of sequence
        with self.assertRaises(IndexError):
            seq[-len(seq) - 1]  # Index before start of sequence
        self.assertEqual(seq[-1], 5)  # Last element
        self.assertEqual(seq[0], 0)  # First element

    def _testGetSlice(self, seq: Sequence[float]) -> None:
        self.assertSequenceEqual(seq[:], [0, 1, 2, 5])
        self.assertSequenceEqual(seq[:], [0, 1, 2, 5])
        self.assertSequenceEqual(seq[:2], [0, 1])
        self.assertSequenceEqual(seq[2:], [2, 5])
        self.assertSequenceEqual(seq[50:], [])
        self.assertSequenceEqual(seq[-2:], [2, 5])
        self.assertSequenceEqual(seq[-100:42], [0, 1, 2, 5])
        self.assertSequenceEqual(seq[42:-100], [])
        self.assertSequenceEqual(seq[2:1], [])
        self.assertSequenceEqual(seq[1::2], [1, 5])
        self.assertSequenceEqual(seq[::2], [0, 2])
        self.assertSequenceEqual(seq[::-1], [5, 2, 1, 0])
        self.assertSequenceEqual(seq[::-2], [5, 1])
        self.assertSequenceEqual(seq[1:2:-1], [])
        self.assertSequenceEqual(seq[3:1:-1], [5, 2])
        self.assertSequenceEqual(seq[-100:42:-1], [])
        self.assertSequenceEqual(seq[42:-100:-1], [5, 2, 1, 0])
        self.assertSequenceEqual(seq[50::-1], [5, 2, 1, 0])
        self.assertSequenceEqual(seq[-2::-1], [2, 1, 0])

    def _testSetSlice(
        self, seq: MutableSequence[float], refseq: Sequence[float]
    ) -> None:
        seq[1:3] = [10, 11, 12]
        self.assertSequenceEqual(refseq[:], [0, 10, 11, 12, 5])
        seq[:] = []
        self.assertSequenceEqual(refseq[:], [])
        seq[:] = range(10)
        self.assertSequenceEqual(refseq[:], list(range(10)))
        with self.assertRaises(ValueError):
            seq[2:9:2] = [1, 2]  # Wrong length for extended slice assignment
        seq[2:8:2] = [20, 40, 60]
        self.assertSequenceEqual(refseq[:], [0, 1, 20, 3, 40, 5, 60, 7, 8, 9])
        del seq[3:9:2]
        self.assertSequenceEqual(refseq[:], [0, 1, 20, 40, 60, 8, 9])

        with self.assertRaises(TypeError):
            seq[1:3] = 5  # type: ignore[call-overload]
        with self.assertRaises(TypeError):
            seq[2:8:2] = ["20", "40", "60"]  # type: ignore[list-item]

        seq[2:5] = seq
        self.assertSequenceEqual(refseq[:], [0, 1, 0, 1, 20, 40, 60, 8, 9, 8, 9])
        del seq[:2]
        del seq[-2:]
        self.assertSequenceEqual(refseq[:], [0, 1, 20, 40, 60, 8, 9])

        seq[:] = range(5)
        # Contiguous slice assignment that only inserts (low == high)
        seq[2:2] = [97, 98]
        self.assertSequenceEqual(refseq[:], [0, 1, 97, 98, 2, 3, 4])
        # Contiguous slice past the end appends
        seq[100:] = [99]
        self.assertSequenceEqual(refseq[:], [0, 1, 97, 98, 2, 3, 4, 99])

        seq[42:-100] = []
        self.assertSequenceEqual(refseq[:], [0, 1, 97, 98, 2, 3, 4, 99])
        seq[42:-100] = [100, 101]
        self.assertSequenceEqual(refseq[:], [0, 1, 97, 98, 2, 3, 4, 99, 100, 101])
        seq[42:43] = [102, 103]
        self.assertSequenceEqual(
            refseq[:], [0, 1, 97, 98, 2, 3, 4, 99, 100, 101, 102, 103]
        )

        # Extended slice assignment with a negative step
        seq[:] = range(10)
        seq[::-1] = range(10, 20)
        self.assertSequenceEqual(refseq[:], [19, 18, 17, 16, 15, 14, 13, 12, 11, 10])
        seq[:] = range(10)
        seq[::-2] = [10, 20, 30, 40, 50]
        self.assertSequenceEqual(refseq[:], [0, 50, 2, 40, 4, 30, 6, 20, 8, 10])
        seq[:] = range(10)
        seq[6:2:-1] = [60, 50, 40, 30]
        self.assertSequenceEqual(refseq[:], [0, 1, 2, 30, 40, 50, 60, 7, 8, 9])
        seq[6:6:-1] = []
        self.assertSequenceEqual(refseq[:], [0, 1, 2, 30, 40, 50, 60, 7, 8, 9])
        with self.assertRaises(ValueError):
            seq[::-2] = [1, 2]  # Wrong length for extended slice assignment
        seq[-100:42:-1] = []
        self.assertSequenceEqual(refseq[:], [0, 1, 2, 30, 40, 50, 60, 7, 8, 9])
        with self.assertRaises(ValueError):
            seq[-100:42:-1] = [1, 2]  # Wrong length for extended slice assignment

        # Self-assignment to a reversed slice must copy the source first
        seq[:] = range(5)
        seq[::-1] = seq
        self.assertSequenceEqual(refseq[:], [4, 3, 2, 1, 0])

        # Deletion with a negative step
        seq[:] = range(10)
        del seq[::-2]
        self.assertSequenceEqual(refseq[:], [0, 2, 4, 6, 8])
        seq[:] = range(10)
        del seq[6:2:-1]
        self.assertSequenceEqual(refseq[:], [0, 1, 2, 7, 8, 9])
        del seq[-100:42:-1]
        self.assertSequenceEqual(refseq[:], [0, 1, 2, 7, 8, 9])
        del seq[::-1]
        self.assertSequenceEqual(refseq[:], [])

        # Single-element extended slices (the i > 0 advance is never taken)
        seq[:] = range(10)
        seq[1:2:2] = [99]
        self.assertSequenceEqual(refseq[:], [0, 99, 2, 3, 4, 5, 6, 7, 8, 9])
        seq[1:0:-1] = [88]
        self.assertSequenceEqual(refseq[:], [0, 88, 2, 3, 4, 5, 6, 7, 8, 9])
        del seq[1:2:2]
        self.assertSequenceEqual(refseq[:], [0, 2, 3, 4, 5, 6, 7, 8, 9])

        # Empty extended slices: a zero-length assignment is a no-op, but a
        # non-empty source is still rejected, and deletion does nothing.
        seq[:] = range(10)
        seq[3:3:2] = []
        self.assertSequenceEqual(refseq[:], list(range(10)))
        del seq[3:3:2]
        self.assertSequenceEqual(refseq[:], list(range(10)))
        with self.assertRaises(ValueError):
            seq[3:3:2] = [1]  # Non-empty source for an empty extended slice

        # Leave the sequence in a known, non-empty state for later tests
        seq[:] = range(10)
        self.assertSequenceEqual(refseq[:], list(range(10)))

    def _testRepeat(self, seq: MutableSequence[float], refseq: Sequence[float]) -> None:
        n = len(seq)
        seq *= 2  # type: ignore[operator,assignment]
        self.assertEqual(len(refseq), 2 * n)
        b: MutableSequence[float] = seq * 2  # type: ignore[operator,assignment]
        self.assertEqual(len(refseq), 2 * n)
        for i in range(n):
            self.assertEqual(seq[i], seq[n + i])
        self.assertEqual(len(b), 4 * n)

    def _testConcat(self, seq: MutableSequence[float], refseq: Sequence[float]) -> None:
        n = len(seq)
        seq += refseq
        self.assertEqual(len(refseq), 2 * n)
        b: MutableSequence[float] = seq + refseq  # type: ignore[operator]
        self.assertEqual(len(refseq), 2 * n)
        for i in range(n):
            self.assertEqual(seq[i], seq[n + i])
        self.assertEqual(len(b), 4 * n)

    def _testSequence(
        self, seq: MutableSequence[float], refseq: Sequence[float]
    ) -> None:
        self.assertIsInstance(seq, _lass.Sequence)
        self._testClear(seq, refseq)
        self._testReserve(seq)
        self._testAppend(seq, refseq)
        self._testRepr(seq)
        self._testPop(seq, refseq)
        self._testSetItem(seq, refseq)
        self._testContains(seq)
        self._testGetItem(seq)
        self._testGetSlice(seq)
        self._testSetSlice(seq, refseq)
        self._testRepeat(seq, refseq)
        self._testConcat(seq, refseq)

    def _testConstSequence(
        self, seq: Sequence[float], mutseq: MutableSequence[float]
    ) -> None:
        self.assertIsInstance(seq, _lass.Sequence)

        # Test that none of these operations are allowed on a const sequence
        with self.assertRaises(TypeError):
            seq[0:-1] = range(10)  # type: ignore[index]
        with self.assertRaises(TypeError):
            seq[3] = 5  # type: ignore[index]
        with self.assertRaises(TypeError):
            del seq[100]  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            seq.clear()  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            seq.reserve(5)  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            seq.append(5)  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            seq.pop()  # type: ignore[attr-defined]
        with self.assertRaises(TypeError):
            seq += [123]  # type: ignore[operator]
        with self.assertRaises(TypeError):
            seq *= 2  # type: ignore[assignment, operator]

        # load some values through refmutseq
        mutseq[:] = [0, 1, 2, 5]
        self._testContains(seq)
        self._testGetItem(seq)
        self._testGetSlice(seq)

    def _testIterationUnderModification(self, seq: MutableSequence[float]) -> None:
        items = [1.0, 1.1, 1.2]
        extra = 1.3
        seq[:] = items

        # growing while iterating
        visited: list[float] = []
        for item in seq:
            if item == 1.1:
                seq.append(extra)
            visited.append(item)
        self.assertListEqual(visited, [*items, extra])

        # shrinking while iterating
        visited = []
        for item in seq:
            if item == 1.1:
                _ = seq.pop()
            visited.append(item)
        self.assertListEqual(visited, items)

        # iterator stays exhausted even if container grows again
        it = iter(seq)
        _ = list(it)  # exhaust iterator
        seq.append(1.4)
        with self.assertRaises(StopIteration):
            next(it)

    def _testIteratorInvalidation(self, seq: MutableSequence[float]) -> None:
        def assertInvalidates(mutate: Callable[[], object]) -> None:
            seq[:] = range(5)
            it = iter(seq)
            _ = next(it)
            mutate()
            with self.assertRaises(RuntimeError):
                _ = next(it)

        assertInvalidates(lambda: seq.append(5))
        assertInvalidates(lambda: seq.pop())
        assertInvalidates(lambda: seq.__delitem__(1))  # del seq[1]
        assertInvalidates(lambda: seq.__delitem__(slice(None, None, 2)))  # del seq[::2]
        assertInvalidates(lambda: seq.__setitem__(slice(1, 3), [7]))  # seq[1:3] = [7]
        assertInvalidates(lambda: seq.__iadd__([5]))  # seq += [5]
        assertInvalidates(lambda: seq.__imul__(2))  # type: ignore[attr-defined]
        assertInvalidates(seq.clear)

        # except if you've already finished iterating ...
        seq[:] = range(5)
        it = iter(seq)
        self.assertEqual(list(it), [0, 1, 2, 3, 4])
        seq.append(5)
        with self.assertRaises(StopIteration):
            _ = next(it)

        # assigning items or a same-length extended slice doesn't change the structure
        seq[:] = range(5)
        it = iter(seq)
        _ = next(it)
        seq[1] = 10
        self.assertEqual(next(it), 10)
        seq[::2] = [20, 22, 24]
        self.assertEqual(next(it), 22)

    def testWriteableVector(self) -> None:
        bar = embedding.Bar()
        self.assertIsInstance(bar.writeableVector, Sequence)
        self.assertIsInstance(bar.writeableVector, MutableSequence)
        assert bar.writeableVector is not None
        self._testSequence(bar.writeableVector, bar.writeableVector)  # type: ignore[arg-type]
        self._testIterationUnderModification(bar.writeableVector)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            bar.writeableVector = 123  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            bar.writeableVector = {1: 2, 3: 4}  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            bar.writeableVector = ["123"]  # type: ignore[list-item]
        bar.writeableVector = range(3)
        # self.assertEqual(bar.writeableVector, [0, 1, 2])  FIXME
        self.assertListEqual(list(bar.writeableVector), [0, 1, 2])

    def testWriteableList(self) -> None:
        bar = embedding.Bar()
        assert bar.writeableList is not None
        self._testSequence(bar.writeableList, bar.writeableList)  # type: ignore[arg-type]
        self._testIteratorInvalidation(bar.writeableList)  # type: ignore[arg-type]

    def testWriteableDeque(self) -> None:
        bar = embedding.Bar()
        assert bar.writeableDeque is not None
        self._testSequence(bar.writeableDeque, bar.writeableDeque)  # type: ignore[arg-type]
        self._testIterationUnderModification(bar.writeableDeque)  # type: ignore[arg-type]

    def testWriteableStaticVector(self) -> None:
        bar = embedding.Bar()
        assert bar.writeableStaticVector is not None
        self._testSequence(bar.writeableStaticVector, bar.writeableStaticVector)  # type: ignore[arg-type]
        self._testIterationUnderModification(bar.writeableStaticVector)  # type: ignore[arg-type]

    def testConstVector(self) -> None:
        bar = embedding.Bar()
        assert bar.constVector is not None
        assert bar.writeableVector is not None
        self._testConstSequence(bar.constVector, bar.writeableVector)  # type: ignore[arg-type]

    def testConstList(self) -> None:
        bar = embedding.Bar()
        assert bar.constList is not None
        assert bar.writeableList is not None
        self._testConstSequence(bar.constList, bar.writeableList)  # type: ignore[arg-type]

    def testConstDeque(self) -> None:
        bar = embedding.Bar()
        assert bar.constDeque is not None
        assert bar.writeableDeque is not None
        self._testConstSequence(bar.constDeque, bar.writeableDeque)  # type: ignore[arg-type]


class TestDocstrings(unittest.TestCase):
    def testDocstrings(self) -> None:
        self.assertEqual(embedding.__doc__, "Documentation for module embedding")
        self.assertEqual(embedding.PythonFoo.__doc__, "Documentation for class Foo.")
        self.assertEqual(embedding.Bar.tester.__doc__, "tester doc")
        self.assertEqual(embedding.Bar.InnerClass.__doc__, "InnerClass of Bar")
        self.assertEqual(embedding.ClassB.properImagine.__doc__, "blabla")


class TestMethods(unittest.TestCase):
    def testMethods(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar.aMoreComplexFunction(3.0, 5.0), 8.0)
        self.assertEqual(
            bar.testAutomaticFunctionExport(5, 6.0),
            "C++ testAutomaticFunctionExport : 11",
        )
        self.assertEqual(
            bar.complexArguments("a string"), "complexArguments: 'a string'"
        )
        box = ((10, 20, 30), (100, 200, 300))
        matrix = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16))
        answer = """size of box along y axis is 180
transformation: ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16))
"""
        self.assertEqual(bar.primArguments(box, "y", matrix), answer)

        # matrix2 is not exactly the right type, but it should work
        box2 = [[10, 20, 30], [100, 200, 300]]
        matrix2 = [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]]
        self.assertEqual(bar.primArguments(box2, "y", matrix2), answer)  # type: ignore[arg-type]

    def testFreeMethods(self) -> None:
        bar = embedding.Bar()
        # bar has a virtual function table, whose vptr sits before PyObject base
        address = id(bar) - POINTER_SIZE
        num_hexdigits = 2 * POINTER_SIZE
        if os.name == "nt":
            str_address = f"{'0' * num_hexdigits}{address:X}"[-num_hexdigits:]
        else:
            str_address = f"0x{address:x}"
        self.assertEqual(
            bar.freeMethodA("been here"),
            f"freeMethodA(const Bar&, const std::string&): {str_address} been here",
        )
        self.assertEqual(
            bar.freeMethodB("done that"),
            f"freeMethodB(Bar*, const std::string&): {str_address} done that",
        )

    def testStdFunction(self) -> None:
        bar = embedding.Bar(12, "bar")
        self.assertEqual(bar.stdFunctionAdder(4), 16)

    def testLambda(self) -> None:
        bar = embedding.Bar(12, "bar")
        self.assertEqual(bar.lambdaMultiplier(3), 36)
        self.assertEqual(bar.lambdaDivider(2), 6)

    def testCallback(self) -> None:
        bar = embedding.Bar(12, "bar")
        self.assertEqual(bar.callbackAdder(4), 16)


class TestClassName(unittest.TestCase):
    def testClassName(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar.__class__, embedding.Bar)
        self.assertEqual(embedding.Bar.__class__, type)
        self.assertEqual(embedding.Bar.__name__, "Bar")
        self.assertEqual(embedding.Bar.__module__, "embedding")
        self.assertEqual(embedding.Bar.__qualname__, "Bar")

    def testInnerClassName(self) -> None:
        innerClass = embedding.Bar.InnerClass("the answer is 42")
        self.assertEqual(innerClass.__class__, embedding.Bar.InnerClass)
        self.assertEqual(embedding.Bar.InnerClass.__class__, type)
        self.assertEqual(embedding.Bar.InnerClass.__name__, "InnerClass")
        self.assertEqual(embedding.Bar.InnerClass.__module__, "embedding")
        self.assertEqual(embedding.Bar.InnerClass.__qualname__, "Bar.InnerClass")

    def testEnumClassName(self) -> None:
        color = embedding.Color.BLUE
        self.assertEqual(color.__class__, embedding.Color)
        self.assertEqual(embedding.Color.__name__, "Color")
        self.assertEqual(embedding.Color.__module__, "embedding")
        self.assertEqual(embedding.Color.__qualname__, "Color")

    def testClassEnumName(self) -> None:
        shape = embedding.Bar.Shape.CIRCLE
        self.assertEqual(shape.__class__, embedding.Bar.Shape)
        self.assertEqual(embedding.Bar.Shape.__name__, "Shape")
        self.assertEqual(embedding.Bar.Shape.__module__, "embedding")
        self.assertEqual(embedding.Bar.Shape.__qualname__, "Bar.Shape")


class TestTypeSafety(unittest.TestCase):
    def testTypeSafety(self) -> None:
        embedding.Bar.aStaticMethod(3.14)
        with self.assertRaises(TypeError):
            embedding.Bar.aStaticMethod("crash here")  # type: ignore[arg-type]

        bar = embedding.Bar()
        bar.myInt = 123
        with self.assertRaises(TypeError):
            bar.myInt = "bogus"  # type: ignore[assignment]


class TestProperties(unittest.TestCase):
    def testGetSetter(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar.myInt, 0)
        bar.myInt = 5
        self.assertEqual(bar.myInt, 5)
        with self.assertRaises(TypeError):
            bar.myInt = "foo"  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            bar.myInt = 3.14  # type: ignore[assignment]

    def testObjectProperty(self) -> None:
        bar = embedding.Bar()
        self.assertIs(bar.foo, None)
        foo = embedding.PythonFoo(6, "world!")
        bar.foo = foo
        self.assertIs(bar.foo, foo)
        bar.foo = None
        self.assertIs(bar.foo, None)

    def testSetterByRef(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar.cool, 1)
        bar.cool = 2.5
        self.assertEqual(bar.cool, 2.5)
        with self.assertRaises(TypeError):
            bar.cool = "foo"  # type: ignore[assignment]

    def testPublicProperty(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar.publicInt, 42)
        bar.publicInt = 60
        self.assertEqual(bar.publicInt, 60)
        with self.assertRaises(TypeError):
            bar.publicInt = "foo"  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            bar.publicInt = 3.14  # type: ignore[assignment]

    def testFreeProperty(self) -> None:
        b = embedding.ClassB()
        self.assertEqual(b.properImagine, 1)
        b.properImagine = 2
        self.assertEqual(b.properImagine, 2)
        with self.assertRaises(TypeError):
            b.properImagine = "foo"  # type: ignore[assignment]
        with self.assertRaises(TypeError):
            b.properImagine = 3.14  # type: ignore[assignment]

    def testFreePropertyConst(self) -> None:
        b = embedding.ClassB()
        self.assertEqual(b.properImagineRO, 1)
        with self.assertRaises(AttributeError):
            b.properImagineRO = 2  # type: ignore[misc]
        with self.assertRaises(AttributeError):
            b.properImagineRO = "foo"  # type: ignore[assignment,misc]
        with self.assertRaises(AttributeError):
            b.properImagineRO = 3.14  # type: ignore[assignment,misc]


class TestSignatures(unittest.TestCase):
    def testCString(self) -> None:
        self.assertEqual(embedding.testCStringSupport("Hello World!"), "Hello World!")


class TestOperators(unittest.TestCase):
    def testCallOperator(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar(4), 8)
        self.assertEqual(bar("hallo"), "HALLO")
        self.assertEqual(bar(3.5), 1.75)

    def testStrOperator(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(str(bar), "A free __str__ representation of Bar")
        self.assertEqual(repr(bar), "A free __repr__ representation of Bar")

    def testNumericOperators(self) -> None:
        a = embedding.Cyclic(0, 3)
        self.assertEqual(a.value, 0)
        self.assertEqual(a.period, 3)
        b = a + 1
        self.assertEqual(b.value, 1)
        self.assertEqual(b.period, 3)
        c = a + 5
        self.assertEqual(c.value, 2)
        self.assertEqual(c.period, 3)
        d = 2 + a
        self.assertEqual(d.value, 2)
        self.assertEqual(d.period, 3)
        e = c**2
        self.assertEqual(e.value, 1)
        self.assertEqual(e.period, 3)
        f = c**3
        self.assertEqual(f.value, 2)
        self.assertEqual(f.period, 3)
        g = pow(c, 3, 10)
        self.assertEqual(g.value, 8)
        self.assertEqual(g.period, 10)

    def testContainsOperator(self) -> None:
        bar = embedding.Bar()
        self.assertFalse("key" in bar)
        bar["key"] = "lock"
        self.assertTrue("key" in bar)
        with self.assertRaises(TypeError):
            _ = 2.0 in bar

        overloaded = embedding.ClassMap()
        self.assertFalse("key" in overloaded)
        self.assertFalse(2.0 in overloaded)
        overloaded["key"] = 2.0
        self.assertTrue("key" in overloaded)
        self.assertTrue(2.0 in overloaded)


def expectedFailureIf(condition: bool) -> Callable[[Any], Any]:
    """Decorator to mark a test as expected failure if the condition is True."""
    if condition:
        return unittest.expectedFailure

    def decorator(test_item: unittest.TestCase) -> unittest.TestCase:
        return test_item

    return decorator


class TestStaticMembers(unittest.TestCase):
    def testClassConstants(self) -> None:
        self.assertEqual(embedding.Bar.CONST, 5)

    def testClassConstantsImmutability(self) -> None:
        with self.assertRaises(TypeError):
            embedding.Bar.CONST = 6  # type: ignore[misc]

    def testInnerClasses(self) -> None:
        innerClass = embedding.Bar.InnerClass("the answer is 42")
        self.assertEqual(innerClass.talkTo("Arthur"), "Arthur, the answer is 42.\n")
        self.assertEqual(inspect.getdoc(embedding.Bar.InnerClass), "InnerClass of Bar")

    def testStaticMethods(self) -> None:
        self.assertEqual(embedding.Bar.aStaticMethod(3.14), 3)
        bar = embedding.Bar()
        self.assertEqual(bar.aStaticMethod(5.1), 5)

    def testStaticStdFunction(self) -> None:
        self.assertEqual(embedding.Bar.stdFunctionStatic(4), 40)
        bar = embedding.Bar()
        self.assertEqual(bar.stdFunctionStatic(3), 30)

    def testStaticLambda(self) -> None:
        self.assertEqual(embedding.Bar.lambdaStatic(4, 2), 42)
        bar = embedding.Bar()
        self.assertEqual(bar.lambdaStatic(3, 1), 31)


class TestOverloading(unittest.TestCase):
    def testOverloadedFunctions(self) -> None:
        self.assertEqual(embedding.overloaded(5), 10)
        self.assertEqual(embedding.overloaded("hello!"), "HELLO!")
        self.assertEqual(embedding.overloaded(0.3 + 0.4j), 0.5)

    def testOverloadedMethods(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(bar.tester("a string"), "complexArguments: 'a string'")
        box = ((10, 20, 30), (100, 200, 300))
        matrix = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16))
        answer = """size of box along y axis is 180
transformation: ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16))
"""
        self.assertEqual(bar.tester(box, "y", matrix), answer)
        matrix2 = ((1, 2, 3, 4), [5, 6, 7, 8], (9, 10, 11, 12), (13, 14, 15, 16))
        self.assertEqual(bar.tester(box, "y", matrix2), answer)  # type: ignore[call-overload]


class TestSpecialFunctionsAndOperators(unittest.TestCase):
    def testSequenceProtocol(self) -> None:
        c = embedding.ClassB()
        self.assertEqual(len(c), 5)
        self.assertEqual(c[1], 1)


class TestTuples(unittest.TestCase):
    def assertSequenceAlmostEqual(
        self,
        first: Sequence[float],
        second: Sequence[float],
        places: int = 7,
        msg: str | None = None,
    ) -> None:
        msg = msg or f"{first!r} != {second!r} within {places!r} places"
        self.assertEqual(len(first), len(second), msg)
        for a, b in zip(first, second):
            self.assertAlmostEqual(a, b, places=places, msg=msg)

    def testVariableLength(self) -> None:
        bar = embedding.Bar()
        self.assertSequenceAlmostEqual(bar.rgba((0.1, 0.2, 0.3)), (0.1, 0.2, 0.3, 1.0))
        self.assertSequenceAlmostEqual(
            bar.rgba([0.1, 0.2, 0.3, 0.4]),  # type: ignore[arg-type]
            (0.1, 0.2, 0.3, 0.4),
        )
        with self.assertRaises(TypeError):
            bar.rgba([])  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            bar.rgba((0.1, 0.2))  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            bar.rgba((0.1, 0.2, 0.3, 0.4, 0.5))  # type: ignore[arg-type]


class TestConstructors(unittest.TestCase):
    def testOverloadedConstructors(self) -> None:
        barA = embedding.Bar()
        self.assertEqual(barA.myInt, 0)

        barB = embedding.Bar(5, "hello")
        self.assertEqual(barB.myInt, 5)
        self.assertEqual(barB.myString, "hello")

    def testFreeConstructors(self) -> None:
        classB = embedding.ClassB(5)
        self.assertEqual(classB.properImagine, 5)

        barC = embedding.Bar(2, "abc", 0.125)
        self.assertEqual(barC.myInt, 2)
        self.assertEqual(barC.myString, "abc")
        self.assertEqual(barC.cool, 0.125)

        barD = embedding.Bar(42)
        self.assertEqual(barD.myInt, 42)

        barE = embedding.Bar(0.25)
        self.assertEqual(barE.cool, 0.25)


class TestShadowHierarchy(unittest.TestCase):
    def testBacon(self) -> None:
        bacon = embedding.Bacon()
        self.assertEqual(bacon.virtualWho(), "Bacon")
        self.assertEqual(bacon.overridenWho(), "Bacon")
        self.assertEqual(bacon.__class__, embedding.Bacon)
        self.assertEqual(bacon.__class__.__bases__, (embedding.Ham,))
        sup: embedding.Ham = super(bacon.__class__, bacon)  # type: ignore[assignment]
        self.assertEqual(sup.virtualWho(), "Bacon")
        self.assertEqual(sup.overridenWho(), "Ham")
        bacon2 = embedding.spamToCppByPointer(bacon)
        self.assertIsInstance(bacon2, embedding.Bacon)
        self.assertIs(bacon2, bacon)
        bacon3 = bacon.clone()
        if TYPE_CHECKING:
            assert_type(bacon3, embedding.Bacon)
        self.assertIsInstance(bacon3, embedding.Bacon)

    def testHam(self) -> None:
        ham = embedding.Ham()
        self.assertEqual(ham.virtualWho(), "Ham")
        self.assertEqual(ham.overridenWho(), "Ham")
        ham2 = embedding.spamToCppByPointer(ham)
        self.assertIsInstance(ham2, embedding.Ham)
        self.assertIs(ham2, ham)
        ham3 = ham.clone()
        if TYPE_CHECKING:
            assert_type(ham3, embedding.Ham)
        self.assertIsInstance(ham3, embedding.Ham)

    def testEggs(self) -> None:
        eggs = embedding.Eggs(3)
        self.assertEqual(eggs.virtualWho(), "3 Eggs")
        self.assertEqual(eggs.overridenWho(), "3 Eggs")
        self.assertEqual(eggs.number, 3)
        eggs.number = 4
        self.assertEqual(eggs.number, 4)
        eggs2 = embedding.spamToCppByPointer(eggs)
        self.assertIsInstance(eggs2, embedding.Eggs)
        self.assertIs(eggs2, eggs)
        eggs3 = eggs.clone()
        if TYPE_CHECKING:
            assert_type(eggs3, embedding.Eggs)
        self.assertIsInstance(eggs3, embedding.Eggs)

    def testSpam(self) -> None:
        spam = embedding.makeSpam("Bacon")
        self.assertIsNotNone(spam)
        self.assertIsInstance(spam, embedding.Bacon)
        assert spam is not None
        self.assertEqual(spam.virtualWho(), "Bacon")
        self.assertEqual(spam.overridenWho(), "Bacon")
        self.assertFalse(embedding.spamToCppByCopy(spam, spam))
        self.assertTrue(embedding.spamToCppByConstReference(spam, spam))
        self.assertTrue(embedding.spamToCppByReference(spam, spam))
        spam2 = embedding.spamToCppByPointer(spam)
        self.assertIs(spam2, spam)
        spam3 = spam.clone()
        if TYPE_CHECKING:
            assert_type(spam3, embedding.Spam)
        self.assertIsInstance(spam3, embedding.Bacon)


class TestShadowConvertors(unittest.TestCase):
    def testClassC(self) -> None:
        c = embedding.ClassC("hello")
        c2 = embedding.testClassCPtr(c)
        self.assertIsNotNone(c2)
        assert c2 is not None
        self.assertEqual(c2.name, "hello")

        c3 = embedding.testClassCPtr("world")
        self.assertIsNotNone(c3)
        assert c3 is not None
        self.assertEqual(c3.name, "world")

        c4 = embedding.testClassCCopy(c)
        self.assertIsNotNone(c4)
        assert c4 is not None
        self.assertEqual(c4.name, "hello")

        c5 = embedding.testClassCCopy("bye")
        self.assertIsNotNone(c5)
        assert c5 is not None
        self.assertEqual(c5.name, "bye")


class TestCallbacks(unittest.TestCase):
    def setUp(self) -> None:
        self.isCalled = False
        self.arg: str | None = None

    def testCallback0(self) -> None:
        def callback() -> None:
            self.isCalled = True

        embedding.call0(callback)
        self.assertTrue(self.isCalled)

    def testCallback1(self) -> None:
        hi = "hi!"

        def callback(x: str) -> None:
            self.isCalled = True
            self.arg = x

        embedding.call1(callback, hi)
        self.assertTrue(self.isCalled)
        self.assertEqual(self.arg, hi)

    def testCallbackR0(self) -> None:
        hi = "hi!"

        def callback() -> str:
            self.isCalled = True
            return hi

        result = embedding.callR0(callback)
        self.assertTrue(self.isCalled)
        self.assertEqual(result, hi)

    def testCallbackR2(self) -> None:
        a, b = 5, 6
        c = embedding.callR2(lambda x, y: x * y, a, b)
        self.assertEqual(c, a * b)

    def testCallbackException(self) -> None:
        def callback() -> None:
            self.isCalled = True
            d = {"a": 1}
            assert d["b"]  # raises a KeyError

        with self.assertRaises(KeyError):
            embedding.call0(callback)
        self.assertTrue(self.isCalled)


class TestRichCompare(unittest.TestCase):
    def setUp(self) -> None:
        self.a = embedding.Bar(5, "A")
        self.b = embedding.Bar(5, "B")
        self.c = embedding.Bar(6, "C")

    def testEqual(self) -> None:
        a, b, c = self.a, self.b, self.c
        self.assertTrue(a == b)
        self.assertFalse(a == c)
        self.assertFalse(a == None)

    def testLess(self) -> None:
        a, b, c = self.a, self.b, self.c
        self.assertTrue(a < c)
        self.assertFalse(a < b)
        self.assertFalse(c < a)
        self.assertFalse(a < None)

    def testNotEqual(self) -> None:
        a, b, c = self.a, self.b, self.c
        self.assertFalse(a != b)
        self.assertTrue(a != c)
        self.assertTrue(a != None)

    def testGreater(self) -> None:
        a, b, c = self.a, self.b, self.c
        self.assertTrue(c > a)
        self.assertFalse(b > a)
        self.assertFalse(a > c)
        self.assertFalse(a > None)

    def testLessEqual(self) -> None:
        a, b, c = self.a, self.b, self.c
        self.assertTrue(a <= b)
        self.assertTrue(a <= c)
        self.assertFalse(c <= a)
        self.assertFalse(a <= None)

    def testGreaterEqual(self) -> None:
        a, b, c = self.a, self.b, self.c
        self.assertTrue(c >= a)
        self.assertTrue(a >= b)
        self.assertFalse(a >= c)
        self.assertFalse(a >= None)


dummyCounter: int = 0


def dummyCallback0() -> None:
    global dummyCounter
    dummyCounter += 1


def dummyCallback1(adder: int) -> None:
    global dummyCounter
    dummyCounter += adder


class TestMultiCallback(unittest.TestCase):
    def testConstruction(self) -> None:
        global dummyCounter  # ruff: ignore[PLW0602]
        a = embedding.TestCallback()
        # can we grab the object
        cb = a.callback
        # can we add a function to the multi-dispatching callback
        cb.add(dummyCallback0)  # type: ignore[attr-defined]
        # calling a wrapped callback
        cb.call()  # type: ignore[attr-defined]
        self.assertEqual(dummyCounter, 1)
        cb.add(dummyCallback0)  # type: ignore[attr-defined]
        cb.call()  # type: ignore[attr-defined]
        self.assertEqual(dummyCounter, 3)
        cb.reset()  # type: ignore[attr-defined]
        cb()
        self.assertEqual(dummyCounter, 3)
        for i in range(10):
            cb.add(dummyCallback0)  # type: ignore[attr-defined]
        cb()
        self.assertEqual(dummyCounter, 13)
        # checking ref counting
        cb()
        self.assertEqual(dummyCounter, 23)
        # can we pass it as argument and call it in c++
        a.acceptAsArgument(cb)
        self.assertEqual(dummyCounter, 33)
        # can we plainly assign a function without using add, mimicking
        # the behavior of a plain callback
        a.callback = dummyCallback0
        # dropping the call() function a directly calling the () operator
        a.callback()
        self.assertEqual(dummyCounter, 34)

    def testMultiCallback1(self) -> None:
        buf: list[int] = []

        def func(x: int) -> None:
            buf.append(x)

        a = embedding.TestCallback()
        cb = a.callback1
        cb.add(func)  # type: ignore[attr-defined]

        y = 123456789
        cb.call(y)  # type: ignore[attr-defined]
        self.assertSequenceEqual(buf, [y])

    def testAddResetFromCallback(self) -> None:
        # A call runs a snapshot from the callbacks, so a callback added from within a
        # callback is only seen in the next round.
        # The same is true when the MultiCallback is reset from within a callback.
        a = embedding.TestCallback()
        cb = a.callback
        cb.reset()  # type: ignore[attr-defined]
        log: list[str] = []

        def adder() -> None:
            log.append("adder")

            def resetter() -> None:
                log.append("resetter")
                cb.reset()  # type: ignore[attr-defined]
                cb.add(lambda: log.append("new"))  # type: ignore[attr-defined]

            cb.add(resetter)  # type: ignore[attr-defined]
            cb.add(lambda: log.append("resetter added"))  # type: ignore[attr-defined]

        cb.add(adder)  # type: ignore[attr-defined]
        cb()
        self.assertListEqual(log, ["adder"])
        log.clear()
        cb()
        self.assertListEqual(log, ["adder", "resetter", "resetter added"])
        log.clear()
        cb()
        self.assertListEqual(log, ["new"])

    def testResetDuringDelete(self) -> None:
        # reset() destroys the callbacks: a __del__ that uses the MultiCallback must
        # not see the half destroyed list. This is a contrived case, but it's a
        # reproducible bug of what can naturally happen in multi-threaded code on
        # free-threaded Python
        a = embedding.TestCallback()
        cb = a.callback
        cb.reset()  # type: ignore[attr-defined]
        log: list[str] = []

        class Naughty:
            def __call__(self) -> None:
                log.append("call")

            def __del__(self) -> None:
                log.append("del")
                cb()  # will not add "call", as cb should be reset
                cb.add(lambda: log.append("late"))  # type: ignore[attr-defined]

        for _ in range(3):
            cb.add(Naughty())  # type: ignore[attr-defined]
        cb.reset()  # type: ignore[attr-defined]
        self.assertListEqual(log, ["del", "del", "late", "del", "late", "late"])
        log.clear()
        cb()
        self.assertListEqual(log, ["late"] * 3)


class TestStream(unittest.TestCase):
    def testSysStdout(self) -> None:
        with redirect_stdout(io.StringIO()) as buffer:
            embedding.writeStdout("Hello\n")
            embedding.writeStdout("World\n")
        self.assertEqual(buffer.getvalue(), "Hello\nWorld\n")


class MyFloat:
    def __init__(self, value: Any):
        self.value = value

    def __float__(self) -> float:
        return float(self.value)


class MyComplex:
    def __init__(self, value: Any):
        self.value = value

    def __complex__(self) -> complex:
        return complex(self.value)


class MyInt:
    def __init__(self, value: Any):
        self.value = value

    def __index__(self) -> int:
        return int(self.value)


LASS_HAVE_STD_U8STRING: bool = getattr(embedding, "LASS_HAVE_STD_U8STRING", False)
HAVE_LONG_LONG: bool = getattr(embedding, "HAVE_LONG_LONG", False)

skipIfNoU8string = unittest.skipIf(
    not LASS_HAVE_STD_U8STRING, "std::u8string not supported"
)
skipIfNoLongLong = unittest.skipIf(not HAVE_LONG_LONG, "long long not supported")

if TYPE_CHECKING:
    # Trick the type checker that we have testStdU8string
    testStdU8string = embedding.testStdString
    testStdU8stringView = embedding.testStdStringView
    testConstChar8Ptr = embedding.testConstCharPtr
elif LASS_HAVE_STD_U8STRING:
    testStdU8string = embedding.testStdU8string
    testStdU8stringView = embedding.testStdU8stringView
    testConstChar8Ptr = embedding.testConstChar8Ptr


class TestTypes(unittest.TestCase):
    def testStdString(self) -> None:
        self.assertEqual(embedding.testStdString(""), "")
        self.assertEqual(embedding.testStdString("abc"), "abc")
        self.assertEqual(embedding.testStdString("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdString("\0"), "\0")
        self.assertEqual(embedding.testStdString("a\0b"), "a\0b")

    def testStdWstring(self) -> None:
        self.assertEqual(embedding.testStdWstring(""), "")
        self.assertEqual(embedding.testStdWstring("abc"), "abc")
        self.assertEqual(embedding.testStdWstring("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdWstring("\0"), "\0")
        self.assertEqual(embedding.testStdWstring("a\0b"), "a\0b")

    @skipIfNoU8string
    def testStdU8string(self) -> None:
        self.assertEqual(testStdU8string(""), "")
        self.assertEqual(testStdU8string("abc"), "abc")
        self.assertEqual(testStdU8string("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(testStdU8string("\0"), "\0")
        self.assertEqual(testStdU8string("a\0b"), "a\0b")

    def testStdU16string(self) -> None:
        self.assertEqual(embedding.testStdU16string(""), "")
        self.assertEqual(embedding.testStdU16string("abc"), "abc")
        self.assertEqual(embedding.testStdU16string("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdU16string("\0"), "\0")
        self.assertEqual(embedding.testStdU16string("a\0b"), "a\0b")

    def testStdU32string(self) -> None:
        self.assertEqual(embedding.testStdU32string(""), "")
        self.assertEqual(embedding.testStdU32string("abc"), "abc")
        self.assertEqual(embedding.testStdU32string("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdU32string("\0"), "\0")
        self.assertEqual(embedding.testStdU32string("a\0b"), "a\0b")

    def testStdStringView(self) -> None:
        self.assertEqual(embedding.testStdStringView(""), "")
        self.assertEqual(embedding.testStdStringView("abc"), "abc")
        self.assertEqual(embedding.testStdStringView("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdStringView("\0"), "\0")
        self.assertEqual(embedding.testStdStringView("a\0b"), "a\0b")

    def testStdWstringView(self) -> None:
        self.assertEqual(embedding.testStdWstringView(""), "")
        self.assertEqual(embedding.testStdWstringView("abc"), "abc")
        self.assertEqual(embedding.testStdWstringView("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdWstringView("\0"), "\0")
        self.assertEqual(embedding.testStdWstringView("a\0b"), "a\0b")

    @skipIfNoU8string
    def testStdU8stringView(self) -> None:
        self.assertEqual(testStdU8stringView(""), "")
        self.assertEqual(testStdU8stringView("abc"), "abc")
        self.assertEqual(testStdU8stringView("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(testStdU8stringView("\0"), "\0")
        self.assertEqual(testStdU8stringView("a\0b"), "a\0b")

    def testStdU16stringView(self) -> None:
        self.assertEqual(embedding.testStdU16stringView(""), "")
        self.assertEqual(embedding.testStdU16stringView("abc"), "abc")
        self.assertEqual(embedding.testStdU16stringView("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdU16stringView("\0"), "\0")
        self.assertEqual(embedding.testStdU16stringView("a\0b"), "a\0b")

    def testStdU32stringView(self) -> None:
        self.assertEqual(embedding.testStdU32stringView(""), "")
        self.assertEqual(embedding.testStdU32stringView("abc"), "abc")
        self.assertEqual(embedding.testStdU32stringView("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testStdU32stringView("\0"), "\0")
        self.assertEqual(embedding.testStdU32stringView("a\0b"), "a\0b")

    def testConstCharPtr(self) -> None:
        self.assertEqual(embedding.testConstCharPtr(""), "")
        self.assertEqual(embedding.testConstCharPtr("abc"), "abc")
        self.assertEqual(embedding.testConstCharPtr("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testConstCharPtr(None), None)

    def testConstWcharPtr(self) -> None:
        self.assertEqual(embedding.testConstWcharPtr(""), "")
        self.assertEqual(embedding.testConstWcharPtr("abc"), "abc")
        self.assertEqual(embedding.testConstWcharPtr("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testConstWcharPtr(None), None)

    @skipIfNoU8string
    def testConstChar8Ptr(self) -> None:
        self.assertEqual(testConstChar8Ptr(""), "")
        self.assertEqual(testConstChar8Ptr("abc"), "abc")
        self.assertEqual(testConstChar8Ptr("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(testConstChar8Ptr(None), None)

    def testConstChar16Ptr(self) -> None:
        self.assertEqual(embedding.testConstChar16Ptr(""), "")
        self.assertEqual(embedding.testConstChar16Ptr("abc"), "abc")
        self.assertEqual(embedding.testConstChar16Ptr("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testConstChar16Ptr(None), None)

    def testConstChar32Ptr(self) -> None:
        self.assertEqual(embedding.testConstChar32Ptr(""), "")
        self.assertEqual(embedding.testConstChar32Ptr("abc"), "abc")
        self.assertEqual(embedding.testConstChar32Ptr("𐌷𐌴𐌻𐌻𐍉"), "𐌷𐌴𐌻𐌻𐍉")
        self.assertEqual(embedding.testConstChar32Ptr(None), None)

    def testFloatSingle(self) -> None:
        # float to single conversion is not always exact
        inf = float("inf")
        self.assertEqual(embedding.testFloatSingle(0.0), 0.0)
        self.assertEqual(embedding.testFloatSingle(1.0), 1.0)
        self.assertEqual(embedding.testFloatSingle(-1.0), -1.0)
        self.assertEqual(embedding.testFloatSingle(1.5), 1.5)
        self.assertEqual(embedding.testFloatSingle(1e-10), 1.000000013351432e-10)
        self.assertEqual(embedding.testFloatSingle(1e10), 1e10)
        self.assertEqual(embedding.testFloatSingle(1.0000000001), 1.0)
        self.assertEqual(embedding.testFloatSingle(inf), inf)
        self.assertEqual(embedding.testFloatSingle(-inf), -inf)
        self.assertEqual(embedding.testFloatSingle(1e40), inf)
        self.assertEqual(embedding.testFloatSingle(1e400), inf)
        self.assertEqual(embedding.testFloatSingle(1e-50), 0.0)
        self.assertEqual(embedding.testFloatSingle(1e-500), 0.0)
        self.assertTrue(math.isnan(embedding.testFloatSingle(float("nan"))))

        # integer to single conversion isn't always exact, but it follows the same rules as float(x)
        self.assertEqual(float(0), 0.0)
        self.assertEqual(embedding.testFloatSingle(0), 0.0)
        self.assertEqual(float(1234567890), 1234567890.0)
        self.assertEqual(embedding.testFloatSingle(1234567890), 1234567936.0)  # !!!
        self.assertEqual(float(12345678901234567890), 1.2345678901234567e19)
        self.assertEqual(
            embedding.testFloatSingle(12345678901234567890), 1.2345679395506094e19
        )  # !!!
        with self.assertRaises(OverflowError):
            float(2**1024)
        with self.assertRaises(OverflowError):
            embedding.testFloatSingle(2**1024)  # so not inf...

        # Custom objects should be converted to float first
        self.assertEqual(embedding.testFloatSingle(MyFloat(1.5)), 1.5)
        self.assertEqual(embedding.testFloatSingle(MyFloat("inf")), inf)
        self.assertEqual(embedding.testFloatSingle(MyFloat(1e40)), inf)
        self.assertTrue(math.isnan(embedding.testFloatSingle(MyFloat("nan"))))
        with self.assertRaises(OverflowError):
            float(MyFloat(2**1024))

    def testFloatDouble(self) -> None:
        # float to double conversion should be exact
        inf = float("inf")
        self.assertEqual(embedding.testFloatDouble(0.0), 0.0)
        self.assertEqual(embedding.testFloatDouble(1.0), 1.0)
        self.assertEqual(embedding.testFloatDouble(-1.0), -1.0)
        self.assertEqual(embedding.testFloatDouble(1.5), 1.5)
        self.assertEqual(embedding.testFloatDouble(1e-10), 1e-10)
        self.assertEqual(embedding.testFloatDouble(1e10), 1e10)
        self.assertEqual(embedding.testFloatDouble(1.0000000001), 1.0000000001)
        self.assertEqual(embedding.testFloatDouble(inf), inf)
        self.assertEqual(embedding.testFloatDouble(-inf), -inf)
        self.assertEqual(embedding.testFloatDouble(1e40), 1e40)
        self.assertEqual(embedding.testFloatDouble(1e400), inf)
        self.assertEqual(embedding.testFloatDouble(1e-50), 1e-50)
        self.assertEqual(embedding.testFloatDouble(1e-500), 0)
        self.assertTrue(math.isnan(embedding.testFloatDouble(float("nan"))))

        # integer to double conversion isn't always exact, but it follows the same rules as float(x)
        self.assertEqual(float(0), 0.0)
        self.assertEqual(embedding.testFloatDouble(0), 0.0)
        self.assertEqual(float(1234567890), 1234567890.0)
        self.assertEqual(embedding.testFloatDouble(1234567890), 1234567890.0)
        self.assertEqual(float(12345678901234567890), 1.2345678901234567e19)
        self.assertEqual(
            embedding.testFloatDouble(12345678901234567890), 1.2345678901234567e19
        )
        self.assertRaises(OverflowError, float, 2**1024)
        self.assertRaises(
            OverflowError, embedding.testFloatDouble, 2**1024
        )  # so not inf...

        # Custom objects should be converted to float first
        self.assertEqual(embedding.testFloatDouble(MyFloat(1.5)), 1.5)
        self.assertEqual(embedding.testFloatDouble(MyFloat("inf")), inf)
        self.assertEqual(embedding.testFloatDouble(MyFloat(1e400)), inf)
        self.assertTrue(math.isnan(embedding.testFloatDouble(MyFloat("nan"))))
        with self.assertRaises(OverflowError):
            float(MyFloat(2**1024))

    def testComplexFloatSingle(self) -> None:
        inf = float("inf")
        self.assertEqual(embedding.testComplexFloatSingle(0j), 0j)
        self.assertEqual(embedding.testComplexFloatSingle(1 + 2j), 1 + 2j)
        self.assertEqual(embedding.testComplexFloatSingle(-1 - 2j), -1 - 2j)
        self.assertEqual(embedding.testComplexFloatSingle(1.5 + 2.5j), 1.5 + 2.5j)
        self.assertIsInstance(embedding.testComplexFloatSingle(0), complex)
        self.assertEqual(embedding.testComplexFloatSingle(0), 0j)
        self.assertIsInstance(embedding.testComplexFloatSingle(1), complex)
        self.assertEqual(embedding.testComplexFloatSingle(1), 1 + 0j)
        self.assertIsInstance(embedding.testComplexFloatSingle(1.5), complex)
        self.assertEqual(embedding.testComplexFloatSingle(1.5), 1.5 + 0j)
        with self.assertRaises(TypeError):
            embedding.testComplexFloatSingle("1+2j")  # type: ignore[arg-type]
        self.assertEqual(
            embedding.testComplexFloatSingle(complex(+inf, -inf)),
            complex(inf, -inf),
        )
        self.assertEqual(
            embedding.testComplexFloatSingle(complex(1e40, -1e40)),
            complex(inf, -inf),
        )
        self.assertIsInstance(embedding.testComplexFloatSingle(inf), complex)
        self.assertEqual(embedding.testComplexFloatSingle(inf), complex(inf, 0))
        self.assertIsInstance(embedding.testComplexFloatSingle(1e40), complex)
        self.assertEqual(embedding.testComplexFloatSingle(1e40), complex(inf, 0))
        with self.assertRaises(OverflowError):
            complex(2**1024)
        with self.assertRaises(OverflowError):
            embedding.testComplexFloatSingle(2**1024)  # so not inf...
        self.assertIsInstance(
            embedding.testComplexFloatSingle(MyComplex(1.5 + 2.5j)), complex
        )
        self.assertEqual(
            embedding.testComplexFloatSingle(MyComplex(1.5 + 2.5j)), 1.5 + 2.5j
        )
        cmath.isnan(embedding.testComplexFloatSingle(complex(0, float("nan"))))

    def testIntShort(self) -> None:
        self.assertEqual(embedding.testIntShort(0), 0)
        self.assertEqual(embedding.testIntShort(12345), 12345)
        self.assertEqual(embedding.testIntShort(-12345), -12345)
        self.assertEqual(embedding.testIntShort(2**15 - 1), 2**15 - 1)
        self.assertEqual(embedding.testIntShort(-(2**15)), -(2**15))
        with self.assertRaises(OverflowError):
            embedding.testIntShort(2**15)
        with self.assertRaises(OverflowError):
            embedding.testIntShort(-(2**15) - 1)
        with self.assertRaises(OverflowError):
            embedding.testIntLongLong(2**63)
        with self.assertRaises(OverflowError):
            embedding.testIntLongLong(-(2**63) - 1)
        with self.assertRaises(TypeError):
            embedding.testIntShort(1e10)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            embedding.testIntShort("123")  # type: ignore[arg-type]
        myint = MyInt(12345)
        self.assertEqual(embedding.testIntShort(myint), 12345)  # type: ignore[arg-type]

    def testUIntShort(self) -> None:
        self.assertEqual(embedding.testUIntShort(0), 0)
        self.assertEqual(embedding.testUIntShort(12345), 12345)
        self.assertEqual(embedding.testUIntShort(2**16 - 1), 2**16 - 1)
        with self.assertRaises(OverflowError):
            embedding.testUIntShort(-1)
        with self.assertRaises(OverflowError):
            embedding.testUIntShort(2**16)
        with self.assertRaises(OverflowError):
            embedding.testUIntShort(2**64)
        with self.assertRaises(TypeError):
            embedding.testUIntShort(1e10)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            embedding.testUIntShort("123")  # type: ignore[arg-type]
        myint = MyInt(12345)
        self.assertEqual(embedding.testUIntShort(myint), 12345)  # type: ignore[arg-type]

    @skipIfNoLongLong
    def testIntLongLong(self) -> None:
        self.assertEqual(embedding.testIntLongLong(0), 0)
        self.assertEqual(
            embedding.testIntLongLong(1234567890123456789), 1234567890123456789
        )
        self.assertEqual(
            embedding.testIntLongLong(-1234567890123456789), -1234567890123456789
        )
        self.assertEqual(embedding.testIntLongLong(2**63 - 1), 2**63 - 1)
        self.assertEqual(embedding.testIntLongLong(-(2**63)), -(2**63))
        with self.assertRaises(OverflowError):
            embedding.testIntLongLong(2**63)
        with self.assertRaises(OverflowError):
            embedding.testIntLongLong(-(2**63) - 1)
        with self.assertRaises(TypeError):
            embedding.testIntLongLong(1e20)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            embedding.testIntLongLong("123")  # type: ignore[arg-type]
        myint = MyInt(12345)
        self.assertEqual(embedding.testIntLongLong(myint), 12345)  # type: ignore[arg-type]

    @skipIfNoLongLong
    def testUIntLongLong(self) -> None:
        self.assertEqual(embedding.testUIntLongLong(0), 0)
        self.assertEqual(
            embedding.testUIntLongLong(12345678901234567890), 12345678901234567890
        )
        self.assertEqual(embedding.testUIntLongLong(2**64 - 1), 2**64 - 1)
        with self.assertRaises(OverflowError):
            embedding.testUIntLongLong(-1)
        with self.assertRaises(OverflowError):
            embedding.testUIntLongLong(2**64)
        with self.assertRaises(TypeError):
            embedding.testUIntLongLong(1e20)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            embedding.testUIntLongLong("123")  # type: ignore[arg-type]
        myint = MyInt(12345)
        self.assertEqual(embedding.testUIntLongLong(myint), 12345)  # type: ignore[arg-type]

    def testStdTuple(self) -> None:
        x = (True, "Hello")
        y = embedding.testTuple(x)
        self.assertIsInstance(y, tuple)
        self.assertEqual(len(y), 2)
        self.assertIsInstance(y[0], bool)
        self.assertIsInstance(y[1], str)
        self.assertEqual(y, x)

    def testStdVariant(self) -> None:
        self.assertEqual(embedding.testVariant(42), 42)
        self.assertEqual(embedding.testVariant("Hello"), "Hello")
        with self.assertRaises(TypeError):
            embedding.testVariant(3.14)  # type: ignore[arg-type]


class TestBar(unittest.TestCase):
    def testMapProtocol(self) -> None:
        bar = embedding.Bar()
        self.assertEqual(len(bar), 0)
        with self.assertRaises(KeyError):
            _ = bar["foo"]
        with self.assertRaises(TypeError):
            _ = bar[1]  # type: ignore[index]  # should become KeyError?
        bar["foo"] = "spam"
        bar["baz"] = 42
        self.assertEqual(len(bar), 2)
        self.assertEqual(bar["foo"], "spam")
        self.assertEqual(bar["baz"], "42")
        self.assertIn("foo", bar)
        self.assertIn("baz", bar)
        self.assertNotIn("buzz", bar)
        with self.assertRaises(KeyError):
            del bar["buzz"]
        with self.assertRaises(IndexError):
            del bar[42]
        with self.assertRaises(TypeError):
            del bar[(1, 2)]  # type: ignore[call-overload] # should become KeyError?
        del bar["foo"]
        self.assertEqual(len(bar), 1)
        self.assertNotIn("foo", bar)


class TestStdSharedObject(unittest.TestCase):
    @unittest.skipUnless(hasattr(embedding, "StdSharedObject"), "needs std::shared_ptr")
    def testStdSharedObject(self) -> None:
        StdSharedObject = embedding.StdSharedObject
        self.assertEqual(StdSharedObject.constructed(), 0)
        self.assertEqual(StdSharedObject.destructed(), 0)
        self.assertEqual(StdSharedObject.deleted(), 0)

        shared = StdSharedObject.makeShared()
        self.assertIsNotNone(shared)
        assert shared is not None
        self.assertEqual(StdSharedObject.constructed(), 1)
        self.assertEqual(shared.method(), 1)
        self.assertEqual(StdSharedObject.destructed(), 0)
        self.assertEqual(StdSharedObject.deleted(), 0)

        del shared
        self.assertEqual(StdSharedObject.constructed(), 1)
        self.assertEqual(StdSharedObject.destructed(), 1)
        self.assertEqual(StdSharedObject.deleted(), 1)

        unique = StdSharedObject.makeUnique()
        self.assertIsNotNone(unique)
        assert unique is not None
        self.assertEqual(StdSharedObject.constructed(), 2)
        self.assertEqual(unique.method(), 2)
        self.assertEqual(StdSharedObject.destructed(), 1)
        self.assertEqual(StdSharedObject.deleted(), 1)

        del unique
        self.assertEqual(StdSharedObject.constructed(), 2)
        self.assertEqual(StdSharedObject.destructed(), 2)
        self.assertEqual(StdSharedObject.deleted(), 2)


class TestRuntimeVersion(unittest.TestCase):
    def testRuntimeVersion(self) -> None:
        ver = embedding.runtimeVersion()
        if ver & 0xFFFF == 0:
            self.assertEqual(ver, sys.hexversion & 0xFFFF0000)
        else:
            self.assertEqual(ver, sys.hexversion)


class TestEnum(unittest.TestCase):
    def testIntEnum(self) -> None:
        Color = embedding.Color
        self.assertIsInstance(Color.RED, Color)
        self.assertIsInstance(Color.RED, int)
        self.assertEqual(Color.RED.value, 1)
        self.assertEqual(Color.GREEN.value, 2)
        self.assertEqual(Color.BLUE.value, 3)
        self.assertEqual(Color.RED, 1)
        self.assertEqual(Color.GREEN, 2)
        self.assertEqual(Color.BLUE, 3)
        self.assertEqual(str(Color.RED), "1")
        self.assertIs(Color(2), Color.GREEN)
        with self.assertRaises(ValueError):
            _ = Color(123)
        with self.assertRaises(ValueError):
            _ = Color("RED")  # type: ignore[arg-type]
        self.assertIs(embedding.passColor(Color.GREEN), Color.GREEN)
        self.assertIs(embedding.passColor(3), Color.BLUE)
        with self.assertRaises(ValueError):
            _ = embedding.passColor(123)
        with self.assertRaises(TypeError):
            _ = embedding.passColor("green")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _ = embedding.badColor()
        self.assertEqual(list(Color), [Color.RED, Color.GREEN, Color.BLUE])
        self.assertIs(embedding.testColorOverload(Color.RED), Color.RED)
        self.assertIs(embedding.testColorOverload(3), Color.BLUE)
        self.assertEqual(embedding.testColorOverload("green"), "green")

    def testStrEnum(self) -> None:
        Shape = embedding.Bar.Shape
        self.assertIsInstance(Shape.CIRCLE, Shape)
        self.assertIsInstance(Shape.CIRCLE, str)
        if sys.version_info >= (3, 11):
            self.assertIsInstance(Shape.CIRCLE, enum.StrEnum)
        self.assertEqual(Shape.CIRCLE.value, "circle")
        self.assertEqual(Shape.SQUARE.value, "square")
        self.assertEqual(Shape.TRIANGLE.value, "triangle")
        self.assertEqual(Shape.CIRCLE, "circle")
        self.assertEqual(Shape.SQUARE, "square")
        self.assertEqual(Shape.TRIANGLE, "triangle")
        self.assertEqual(str(Shape.SQUARE), "square")
        self.assertIs(Shape("triangle"), Shape.TRIANGLE)
        with self.assertRaises(ValueError):
            if not TYPE_CHECKING:
                # This is a arg-type error on Python 3.11 and later, but not on earlier
                # versions. Can't fix it for both, so avoid type checking it entirely.
                _ = Shape(2)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _ = Shape("notashape")
        self.assertIs(embedding.Bar.passShape(Shape.SQUARE), Shape.SQUARE)
        self.assertIs(embedding.Bar.passShape("triangle"), Shape.TRIANGLE)
        with self.assertRaises(ValueError):
            _ = embedding.Bar.passShape("notashape")
        self.assertIs(embedding.Bar.getShape(), Shape.SQUARE)
        self.assertTrue(embedding.Bar.isTriangle(Shape.TRIANGLE))
        self.assertFalse(embedding.Bar.isTriangle("square"))
        with self.assertRaises(ValueError):
            _ = embedding.Bar.isTriangle("notashape")
        with self.assertRaises(TypeError):
            _ = embedding.Bar.isTriangle(2)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _ = embedding.Bar.badShape()
        self.assertEqual(list(Shape), [Shape.CIRCLE, Shape.SQUARE, Shape.TRIANGLE])
        self.assertIs(embedding.Bar.shapeOverload(Shape.SQUARE), Shape.SQUARE)
        self.assertIs(embedding.Bar.shapeOverload("triangle"), Shape.TRIANGLE)
        self.assertEqual(
            embedding.Bar.shapeOverload(((1, 2, 3), (4, 5, 6))), ((1, 2, 3), (4, 5, 6))
        )

    def testIntFlag(self) -> None:
        Breakfast = embedding.Breakfast
        if sys.version_info < (3, 11):
            self.assertListEqual(
                list(Breakfast),
                [
                    Breakfast.EGG,
                    Breakfast.BACON,
                    Breakfast.SAUSAGE,
                    Breakfast.SPAM,
                    Breakfast.ALL,
                ],
            )
        else:
            self.assertListEqual(
                list(Breakfast),
                [
                    Breakfast.EGG,
                    Breakfast.BACON,
                    Breakfast.SAUSAGE,
                    Breakfast.SPAM,
                ],
            )
        self.assertIsInstance(Breakfast.EGG, Breakfast)
        self.assertIsInstance(Breakfast.BACON, Breakfast)
        self.assertIsInstance(Breakfast.EGG, int)
        self.assertIsInstance(Breakfast.BACON, int)
        self.assertEqual(Breakfast.EGG.value, 1)
        self.assertEqual(Breakfast.BACON.value, 2)
        self.assertEqual(Breakfast.SAUSAGE.value, 4)
        self.assertEqual(Breakfast.SPAM.value, 8)
        self.assertEqual(Breakfast.ALL.value, 15)
        self.assertEqual(Breakfast.EGG, 1)
        self.assertEqual(Breakfast.BACON, 2)
        self.assertEqual(Breakfast.SAUSAGE, 4)
        self.assertEqual(Breakfast.SPAM, 8)
        self.assertEqual(Breakfast.ALL, 15)
        self.assertEqual(Breakfast(0), 0)
        self.assertTrue(Breakfast.EGG)
        self.assertFalse(Breakfast(0))
        eggAndBacon = Breakfast.EGG | Breakfast.BACON
        self.assertIs(eggAndBacon, Breakfast.EGG | Breakfast.BACON)
        self.assertIsInstance(eggAndBacon, Breakfast)
        self.assertIsInstance(eggAndBacon, int)
        self.assertEqual(eggAndBacon.value, 3)
        self.assertEqual(eggAndBacon, 3)
        if not TYPE_CHECKING:
            # These asserts are an arg-type error on Python 3.10, but not on 3.11 and
            # later. Can't fix it for both, so avoid type checking it entirely.
            self.assertIn(Breakfast.EGG, eggAndBacon)
            self.assertIn(Breakfast.BACON, eggAndBacon)
            self.assertNotIn(Breakfast.SAUSAGE, eggAndBacon)
        self.assertEqual(Breakfast.EGG | Breakfast.SPAM, 9)
        self.assertIs(Breakfast(7), Breakfast.EGG | Breakfast.BACON | Breakfast.SAUSAGE)
        self.assertIs(
            Breakfast.EGG | Breakfast.BACON | Breakfast.SAUSAGE | Breakfast.SPAM,
            Breakfast.ALL,
        )
        self.assertIs(Breakfast.EGG & Breakfast.BACON, Breakfast(0))
        outOfRange = Breakfast(1234)  # still allowed, because boundary=KEEP
        self.assertIsInstance(outOfRange, Breakfast)
        self.assertIsInstance(outOfRange, int)
        self.assertEqual(outOfRange.value, 1234)
        if not TYPE_CHECKING:
            # These asserts are an arg-type error on Python 3.10, but not on 3.11 and
            # later. Can't fix it for both, so avoid type checking it entirely.
            self.assertIn(Breakfast.BACON, outOfRange)
            self.assertNotIn(Breakfast.EGG, outOfRange)
        with self.assertRaises(ValueError):
            _ = Breakfast("EGG")  # type: ignore[arg-type]
        self.assertIs(
            embedding.orderBreakfast(Breakfast.BACON), Breakfast.BACON | Breakfast.SPAM
        )
        self.assertIs(
            embedding.orderBreakfast(3),
            Breakfast.EGG | Breakfast.BACON | Breakfast.SPAM,
        )
        self.assertIs(
            embedding.orderBreakfast(
                Breakfast.EGG | Breakfast.BACON | Breakfast.SAUSAGE
            ),
            Breakfast.ALL,
        )
        self.assertIs(embedding.orderBreakfast(0), Breakfast.SPAM)
        with self.assertRaises(OverflowError):
            _ = embedding.orderBreakfast(outOfRange)  # doesn't fit in C++ enum
        with self.assertRaises(OverflowError):
            _ = embedding.orderBreakfast(1234)  # doesn't fit in C++ enum
        with self.assertRaises(TypeError):
            _ = embedding.orderBreakfast("bacon")  # type: ignore[arg-type]

    @unittest.skipIf(sys.version_info < (3, 11), "FlagBoundary.STRICT requires 3.11+")
    def testStrictIntFlag(self) -> None:
        if sys.version_info >= (3, 11):  # for mypy
            StrictFlag = embedding.StrictFlag
            self.assertIsInstance(StrictFlag.A, StrictFlag)
            self.assertIsInstance(StrictFlag.A, int)
            self.assertEqual(StrictFlag.A, 1)
            self.assertEqual(StrictFlag.B, 2)
            self.assertEqual(StrictFlag.C, 4)
            self.assertEqual(StrictFlag.AB, 3)
            self.assertEqual(StrictFlag(0), 0)
            self.assertIs(StrictFlag.AB, StrictFlag.A | StrictFlag.B)
            self.assertIs(StrictFlag.A & StrictFlag.B, StrictFlag(0))
            self.assertIs(embedding.testStrictFlag(StrictFlag.A, 0), StrictFlag.A)
            self.assertIs(embedding.testStrictFlag(StrictFlag.A, 2), StrictFlag.AB)
            self.assertIs(
                embedding.testStrictFlag(StrictFlag.A, 4), StrictFlag.A | StrictFlag.C
            )
            with self.assertRaises(ValueError):
                _ = StrictFlag(8)
            with self.assertRaises(ValueError):
                embedding.testStrictFlag(StrictFlag.A, 8)
        else:
            self.fail("we should not have been here ...")

    def testGenericEnum(self) -> None:
        Weekday = embedding.Weekday
        self.assertIsInstance(Weekday.MONDAY, Weekday)
        self.assertIsInstance(Weekday.MONDAY, enum.Enum)
        self.assertEqual(Weekday.MONDAY.value, (1, "Monday"))
        self.assertEqual(Weekday.TUESDAY.value, (2, "Tuesday"))
        self.assertEqual(Weekday.SUNDAY.value, (7, "Sunday"))
        self.assertIs(Weekday((1, "Monday")), Weekday.MONDAY)
        self.assertIs(Weekday((7, "Sunday")), Weekday.SUNDAY)
        with self.assertRaises(ValueError):
            _ = Weekday((8, "NotADay"))
        with self.assertRaises(ValueError):
            _ = Weekday((1, "WrongName"))
        with self.assertRaises(ValueError):
            _ = Weekday("Monday")
        self.assertIs(embedding.nextDay(Weekday.MONDAY), Weekday.TUESDAY)
        self.assertIs(embedding.nextDay(Weekday.TUESDAY), Weekday.WEDNESDAY)
        self.assertIs(embedding.nextDay(Weekday.SUNDAY), Weekday.MONDAY)  # wraps around
        with self.assertRaises(TypeError):
            self.assertIs(embedding.nextDay((2, "Tuesday")), Weekday.WEDNESDAY)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _ = embedding.nextDay((8, "NotADay"))  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _ = embedding.nextDay("Monday")  # type: ignore[arg-type]
        weekdays = list(Weekday)
        expected_weekdays = [
            Weekday.MONDAY,
            Weekday.TUESDAY,
            Weekday.WEDNESDAY,
            Weekday.THURSDAY,
            Weekday.FRIDAY,
            Weekday.SATURDAY,
            Weekday.SUNDAY,
        ]
        self.assertEqual(weekdays, expected_weekdays)

    def testOldFashionedEnum(self) -> None:
        self.assertEqual(
            embedding.testSomeEnum(embedding.INJECTED_ENUM_VALUE),
            (embedding.INJECTED_ENUM_VALUE, True),
        )
        self.assertEqual(embedding.testSomeEnum(42), (42, True))
        self.assertEqual(embedding.testSomeEnum(666), (666, False))


class TestDatetime(unittest.TestCase):
    def testSystemClock(self) -> None:
        dt = datetime.datetime.fromtimestamp(0)  # ruff: ignore[DTZ006]
        self.assertEqual(embedding.testSystemClock(dt), dt)
        dt2 = datetime.datetime.fromtimestamp(0, tz=datetime.timezone.utc)
        self.assertEqual(embedding.testSystemClock(dt2), dt)
        ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30), name="IST")
        dt3 = datetime.datetime.fromtimestamp(0, tz=ist)
        self.assertNotEqual(dt3.hour, dt2.hour)
        self.assertEqual(embedding.testSystemClock(dt3), dt)

        dt4 = datetime.datetime.now()  # ruff: ignore[DTZ005]
        self.assertEqual(embedding.testSystemClock(dt4), dt4)
        dt5 = dt4.astimezone(datetime.timezone.utc)
        self.assertEqual(embedding.testSystemClock(dt5), dt4)
        dt6 = dt4.astimezone(ist)
        self.assertNotEqual(dt6.hour, dt5.hour)
        self.assertEqual(embedding.testSystemClock(dt6), dt4)

        dt7 = datetime.datetime(2022, 10, 17)  # ruff: ignore[DTZ001]
        self.assertEqual(embedding.testSystemClock(dt7.date()), dt7)  # type: ignore[arg-type]


class TestInjectedClass(unittest.TestCase):
    def testInjectedClass(self) -> None:
        self.assertEqual(
            inspect.getdoc(embedding.InjectedClass), "Class injected into module"
        )


class TestModuleConstants(unittest.TestCase):
    def testModuleConstants(self) -> None:
        self.assertEqual(embedding.emIsThis, 3)
        self.assertEqual(embedding.emAnEnum, 7)
        self.assertEqual(embedding.STRING_CONSTANT, "string constant")
        self.assertEqual(embedding.INTEGER_CONSTANT, 42)
        self.assertEqual(embedding.INJECTED_INTEGER_CONSTANT, 99)
        self.assertEqual(embedding.INJECTED_STRING_CONSTANT, "spam and eggs")
        self.assertIsInstance(embedding.aVectorObject, Sequence)
        self.assertEqual(embedding.FUNCIONAL_CASTED_RED, int(embedding.Color.RED))
        self.assertEqual(embedding.INJECTED_ENUM_VALUE, 42)
        self.assertEqual(embedding.INJECTED_INT_ENUM_VALUE, 42)


class TestNoNone(unittest.TestCase):
    def testNoNoneBar(self) -> None:
        bar = embedding.Bar()
        bar2 = embedding.testNoNoneBar(bar, False)
        self.assertIs(bar2, bar)

        with self.assertRaises(TypeError):
            embedding.testNoNoneBar(None, False)  # type: ignore[arg-type]

        with self.assertRaises(TypeError):
            embedding.testNoNoneBar(bar, True)

    def testNoNoneRaw(self) -> None:
        raw = embedding.rawPointer()
        raw2 = embedding.testNoNoneRaw(raw, False)
        self.assertEqual(raw2.address, raw.address)

        with self.assertRaises(TypeError):
            embedding.testNoNoneRaw(None, False)  # type: ignore[arg-type]

        with self.assertRaises(TypeError):
            embedding.testNoNoneRaw(raw, True)


class TestRawPointer(unittest.TestCase):
    def testRawPyObject(self) -> None:
        x = [1, 2, 3]
        y = embedding.testRawPyObject(x)
        self.assertIs(y, x)


class TestPyObjectPtr(unittest.TestCase):
    def testPyObjectPtr(self) -> None:
        # None should never give a nullptr when translated to PyObject*/TPyObjPtr
        self.assertTrue(embedding.isNoneRaw(None))
        self.assertTrue(embedding.isNoneShared(None))


class TestFunction(unittest.TestCase):
    def testFunctionFromPython(self) -> None:
        def func1(a: int, b: int) -> int:
            return a + b

        def func2(a: int, b: int) -> int:
            return a * b

        def func3(a: int, b: int) -> int:
            raise RuntimeError("blah")

        self.assertEqual(embedding.testFunctionFromPython(func1), 7)
        self.assertEqual(embedding.testFunctionFromPython(func2), 12)
        with self.assertRaises(RuntimeError) as cm:
            embedding.testFunctionFromPython(func3)
        self.assertEqual(str(cm.exception), "blah")

    def testFunctionFromPythonPasstrough(self) -> None:
        def func1(a: int, b: int) -> int:
            return a + b

        self.assertIs(embedding.testFunctionFromPythonPasstrough(func1), func1)

    def testFunctionFromCpp(self) -> None:
        func1 = embedding.testFunctionFromCpp(2)
        self.assertIsInstance(func1, Callable)  # type: ignore[arg-type]
        self.assertEqual(func1(3, 4), 14)
        self.assertEqual(embedding.testFunctionFromPython(func1), 14)
        # when passing a callable originating from C++ through C++, it Python
        # wrapper around it will be deconstructed, and a new one will be made
        # when we come back to Python, so we'll get a different object
        self.assertIsNot(embedding.testFunctionFromPythonPasstrough(func1), func1)

    def testCallbackFromPython(self) -> None:
        def func1(a: int, b: int) -> int:
            return a + b

        def func2(a: int, b: int) -> int:
            return a * b

        def func3(a: int, b: int) -> int:
            raise RuntimeError("blah")

        self.assertEqual(embedding.testCallbackFromPython(func1), 7)
        self.assertEqual(embedding.testCallbackFromPython(func2), 12)
        with self.assertRaises(RuntimeError) as cm:
            embedding.testCallbackFromPython(func3)
        self.assertEqual(str(cm.exception), "blah")

    def testCallbackFromPythonPasstrough(self) -> None:
        def func1(a: int, b: int) -> int:
            return a + b

        self.assertIs(embedding.testCallbackFromPythonPasstrough(func1), func1)

    def testCallbackFromCpp(self) -> None:
        func1 = embedding.testCallbackFromCpp(2)
        self.assertIsInstance(func1, Callable)  # type: ignore[arg-type]
        self.assertEqual(func1(3, 4), 14)
        self.assertEqual(embedding.testCallbackFromPython(func1), 14)
        # when passing a callable originating from C++ through C++, it Python
        # wrapper around it will be deconstructed, and a new one will be made
        # when we come back to Python, so we'll get a different object
        self.assertIsNot(embedding.testCallbackFromPythonPasstrough(func1), func1)


class TestException(unittest.TestCase):
    def testExceptionFromCpp(self) -> None:
        RaisedExceptionType = embedding.RaisedExceptionType
        with self.assertRaises(ValueError):
            embedding.throwException(RaisedExceptionType.InvalidArgument)
        with self.assertRaises(ValueError):
            embedding.throwException(RaisedExceptionType.DomainError)
        with self.assertRaises(ValueError):
            embedding.throwException(RaisedExceptionType.LengthError)
        with self.assertRaises(IndexError):
            embedding.throwException(RaisedExceptionType.OutOfRange)
        with self.assertRaises(ValueError):
            embedding.throwException(RaisedExceptionType.RangeError)
        with self.assertRaises(OverflowError):
            embedding.throwException(RaisedExceptionType.OverflowError)
        with self.assertRaises(ValueError):
            embedding.throwException(RaisedExceptionType.UnderflowError)
        with self.assertRaises(TypeError):
            embedding.throwException(RaisedExceptionType.BadCast)
        with self.assertRaises(MemoryError):
            embedding.throwException(RaisedExceptionType.BadAlloc)
        with self.assertRaises(FileNotFoundError) as cm:
            embedding.throwException(RaisedExceptionType.FileNotFound)
        self.assertEqual(cm.exception.errno, errno.ENOENT)
        if sys.platform == "win32":
            self.assertEqual(cm.exception.winerror, 3)  # ERROR_PATH_NOT_FOUND
        self.assertEqual(cm.exception.filename, "/none1/a")
        self.assertEqual(cm.exception.filename2, "/none2/b")
        with self.assertRaises(OSError) as cm2:
            embedding.throwException(RaisedExceptionType.SystemError)
        self.assertEqual(cm2.exception.errno, errno.ENOTSUP)
        if sys.platform == "win32":
            with self.assertRaises(OSError) as cm3:
                embedding.throwException(RaisedExceptionType.WindowsError)
            self.assertEqual(cm3.exception.winerror, 6)
            self.assertEqual(cm3.exception.errno, errno.EBADF)


class SpamContainer(Protocol):
    @classmethod
    def make(cls, items: Sequence[embedding.Spam]) -> Self: ...

    @classmethod
    def makeConst(cls, items: Sequence[embedding.Spam]) -> Self: ...

    def __iter__(self) -> Iterator[embedding.Spam]: ...


class ResizableSpamContainer(SpamContainer, Protocol):
    def append(self, item: embedding.Spam, /) -> None: ...
    def pop(self, /) -> embedding.Spam: ...


class TestIteratorRanges(unittest.TestCase):
    def testIteratorContainer(self) -> None:
        items = (embedding.Eggs(0), embedding.Ham(), embedding.Eggs(2))
        constContainer = embedding.IteratorContainer(items)
        self.assertListEqual(list(constContainer), list(items))
        for item in constContainer:
            if isinstance(item, embedding.Eggs):
                item.number += 1
        self.assertEqual(items[0].number, 1)
        self.assertEqual(items[2].number, 3)

    def testShadowedIteratorContainer(self) -> None:
        return self._testContainer(embedding.ShadowedIteratorContainer)

    def testShadowedIteratorContainerConst(self) -> None:
        return self._testContainerConst(embedding.ShadowedIteratorContainer)

    def testShadowedFreeIteratorContainer(self) -> None:
        return self._testContainer(embedding.ShadowedFreeIteratorContainer)

    def testShadowedFreeIteratorContainerConst(self) -> None:
        return self._testContainerConst(embedding.ShadowedFreeIteratorContainer)

    def testShadowedMemberIteratorContainer(self) -> None:
        return self._testContainer(embedding.ShadowedMemberIteratorContainer)

    def testShadowedMemberIteratorContainerConst(self) -> None:
        return self._testContainerConst(embedding.ShadowedMemberIteratorContainer)

    def testShadowedIndexContainer(self) -> None:
        return self._testContainer(embedding.ShadowedIndexContainer)

    def testShadowedIndexContainerConst(self) -> None:
        return self._testContainerConst(embedding.ShadowedIndexContainer)

    def testShadowedIndexContainerResize(self) -> None:
        return self._testContainerResize(embedding.ShadowedIndexContainer)

    def testShadowedFreeIndexContainer(self) -> None:
        return self._testContainer(embedding.ShadowedFreeIndexContainer)

    def testShadowedFreeIndexContainerConst(self) -> None:
        return self._testContainerConst(embedding.ShadowedFreeIndexContainer)

    def testShadowedFreeIndexContainerResize(self) -> None:
        return self._testContainerResize(embedding.ShadowedFreeIndexContainer)

    def _testContainer(self, containerType: type[SpamContainer]) -> None:
        items = (embedding.Eggs(0), embedding.Ham(), embedding.Eggs(2))
        container = containerType.make(items)
        self.assertListEqual(list(container), list(items))
        for item in container:
            if isinstance(item, embedding.Eggs):
                item.number += 1
        self.assertEqual(items[0].number, 1)
        self.assertEqual(items[2].number, 3)

    def _testContainerConst(self, containerType: type[SpamContainer]) -> None:
        items = (embedding.Eggs(0), embedding.Ham(), embedding.Eggs(2))
        constContainer = containerType.makeConst(items)
        self.assertTrue([a.address == b.address for a, b in zip(constContainer, items)])
        for item in constContainer:
            if isinstance(item, embedding.Eggs):
                with self.assertRaises(TypeError):
                    item.number += 1
        self.assertEqual(items[0].number, 0)
        self.assertEqual(items[2].number, 2)

    def _testContainerResize(self, containerType: type[ResizableSpamContainer]) -> None:
        items = [embedding.Eggs(0), embedding.Bacon(), embedding.Eggs(2)]
        extra = embedding.Ham()
        container = containerType.make(items)

        # growing while iterating
        visited: list[embedding.Spam] = []
        for item in container:
            if isinstance(item, embedding.Bacon):
                container.append(extra)
            visited.append(item)
        self.assertListEqual(visited, [*items, extra])

        # shrinking while iterating
        visited = []
        for item in container:
            if isinstance(item, embedding.Bacon):
                _ = container.pop()
            visited.append(item)
        self.assertListEqual(visited, items)

        # iterator stays exhausted even if container grows again
        it = iter(container)
        _ = list(it)  # exhaust iterator
        container.append(embedding.Eggs(4))
        with self.assertRaises(StopIteration):
            next(it)


class TestSlice(unittest.TestCase):
    def testSlice(self) -> None:
        self.assertEqual(embedding.testSlice(slice(None), 10), (slice(0, 10, 1), 10))
        self.assertEqual(embedding.testSlice(slice(2, 8, 2), 10), (slice(2, 8, 2), 3))
        self.assertEqual(embedding.testSlice(slice(-3, None), 10), (slice(7, 10, 1), 3))
        # stop is not clamped to start for empty slices
        self.assertEqual(embedding.testSlice(slice(5, 2), 10), (slice(5, 2, 1), 0))
        # in result, stop==-1 means "one before begin of sequence", not "last element"
        self.assertEqual(
            embedding.testSlice(slice(None, None, -1), 10), (slice(9, -1, -1), 10)
        )
        self.assertEqual(
            embedding.testSlice(slice(None, None, -2), 10), (slice(9, -1, -2), 5)
        )
        self.assertEqual(embedding.testSlice(slice(3, 3, -1), 10), (slice(3, 3, -1), 0))
        # start==-1 from PySlice_AdjustIndices is normalized to start = stop = 0
        self.assertEqual(
            embedding.testSlice(slice(-100, 42, -1), 10), (slice(0, 0, -1), 0)
        )
        self.assertEqual(
            embedding.testSlice(slice(None, None, -1), 0), (slice(0, 0, -1), 0)
        )
        # indices beyond Py_ssize_t are clamped instead of raising OverflowError
        self.assertEqual(
            embedding.testSlice(slice(-(2**100), 2**100), 10), (slice(0, 10, 1), 10)
        )
        with self.assertRaises(ValueError):
            embedding.testSlice(slice(None, None, 0), 10)  # step==0 is not allowed
        with self.assertRaises(TypeError):
            embedding.testSlice(slice(1.5, None), 10)
        with self.assertRaises(TypeError):
            embedding.testSlice((0, 10, 1), 10)  # type: ignore[arg-type]


class TestRefCount(unittest.TestCase):
    def testTypeRefCounts(self) -> None:
        gc.collect()  # merge per-thread type refcounts on free-threaded builds
        refsBarType = sys.getrefcount(embedding.Bar)
        lotsOfBars = [embedding.Bar() for _ in range(1000)]
        gc.collect()
        refsBarType2 = sys.getrefcount(embedding.Bar)
        del lotsOfBars
        gc.collect()
        refsBarType3 = sys.getrefcount(embedding.Bar)
        self.assertEqual(refsBarType2, refsBarType + 1000)
        self.assertEqual(refsBarType3, refsBarType)


class TestAlignment(unittest.TestCase):
    def testOverAlignedObjects(self) -> None:
        foos = [embedding.PythonFoo(42, "foo") for _ in range(1000)]
        self.assertTrue(all(foo.isAligned() for foo in foos))
        del foos  # runs aligned operator delete


test = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
testRunner = unittest.TextTestRunner(verbosity=2)
result = testRunner.run(test)
assert result.wasSuccessful()
