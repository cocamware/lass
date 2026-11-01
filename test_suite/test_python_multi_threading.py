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

import sys
import sysconfig
import threading
import unittest

import embedding

NUM_THREADS = 8


def isFreeThreadedBuild() -> bool:
    return bool(sysconfig.get_config_var("Py_GIL_DISABLED"))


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


test = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
testRunner = unittest.TextTestRunner(verbosity=2)
result = testRunner.run(test)
assert result.wasSuccessful()
