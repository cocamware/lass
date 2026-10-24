/**	@file
 *	@author Bram de Greve (bram@cocamware.com)
 *	@author Tom De Muer (tom@cocamware.com)
 *
 *	*** BEGIN LICENSE INFORMATION ***
 *
 *	The contents of this file are subject to the Common Public Attribution License
 *	Version 1.0 (the "License"); you may not use this file except in compliance with
 *	the License. You may obtain a copy of the License at
 *	http://lass.sourceforge.net/cpal-license. The License is based on the
 *	Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to cover
 *	use of software over a computer network and provide for limited attribution for
 *	the Original Developer. In addition, Exhibit A has been modified to be consistent
 *	with Exhibit B.
 *
 *	Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
 *	WARRANTY OF ANY KIND, either express or implied. See the License for the specific
 *	language governing rights and limitations under the License.
 *
 *	The Original Code is LASS - Library of Assembled Shared Sources.
 *
 *	The Initial Developer of the Original Code is Bram de Greve and Tom De Muer.
 *	The Original Developer is the Initial Developer.
 *
 *	All portions of the code written by the Initial Developer are:
 *	Copyright (C) 2026 the Initial Developer.
 *	All Rights Reserved.
 *
 *	Contributor(s):
 *
 *	Alternatively, the contents of this file may be used under the terms of the
 *	GNU General Public License Version 2 or later (the GPL), in which case the
 *	provisions of GPL are applicable instead of those above.  If you wish to allow use
 *	of your version of this file only under the terms of the GPL and not to allow
 *	others to use your version of this file under the CPAL, indicate your decision by
 *	deleting the provisions above and replace them with the notice and other
 *	provisions required by the GPL License. If you do not delete the provisions above,
 *	a recipient may use your version of this file under either the CPAL or the GPL.
 *
 *	*** END LICENSE INFORMATION ***
 */

#include "test_common.h"

#ifdef Py_LIMITED_API
// we always link test suite against the Python interpreter
// so we can use the non-limited API during tests.
#	undef Py_LIMITED_API
#endif

#include "python_embedding.h"
#include "../lass/python/python_api.h"

#include <algorithm>
#include <chrono>
#include <thread>
#include <vector>

namespace
{
	PyThreadState* currentThreadState()
	{
#if PY_VERSION_HEX >= 0x030d0000 // >= 3.13
		return PyThreadState_GetUnchecked();
#elif PY_VERSION_HEX >= 0x030c0000 // >= 3.12
		return _PyThreadState_UncheckedGet();
#else
		// Before 3.12 the current thread state is a single global (the GIL holder), not per-thread
		// storage. Only report it as ours when it was created on this OS thread, and is thus
		// attached to it. Otherwise we'd wrongly see another thread's state while holding no GIL
		// ourselves.
		PyThreadState* const tstate = _PyThreadState_UncheckedGet();
		if (tstate && tstate->thread_id == PyThread_get_thread_ident())
		{
			return tstate;
		}
		return nullptr;
#endif
	}

	lass::num::Tuint64 currentThreadStateID()
	{
		PyThreadState* tstate = currentThreadState();
		return tstate ? PyThreadState_GetID(tstate) : 0u;
	}
}

namespace lass::test
{

void testPythonThreadStateMainThread()
{
	using namespace lass::python;

	initPythonEmbedding();
	EnsureThreadState ts;
	num::Tuint64 tsID = currentThreadStateID();
	LASS_TEST_CHECK(tsID != 0u);

	// nested
	{
		EnsureThreadState ts2;
		LASS_TEST_CHECK_EQUAL(currentThreadStateID(), tsID);
	}
	LASS_TEST_CHECK_EQUAL(currentThreadStateID(), tsID);

	// detach, re-attach
	{
		DetachThreadState detach;
		LASS_TEST_CHECK_EQUAL(currentThreadStateID(), 0u);
		{
			EnsureThreadState ts3;
			LASS_TEST_CHECK_EQUAL(currentThreadStateID(), tsID);
		}
	}
	LASS_TEST_CHECK_EQUAL(currentThreadStateID(), tsID);

	// raw detach, re-attach
	PyThreadState* const tstate = PyGILState_GetThisThreadState();
	LASS_TEST_CHECK(tstate);
	LASS_TEST_CHECK_EQUAL(tstate, currentThreadState());
	{
		PyThreadState* saved = PyEval_SaveThread(); // as Py_BEGIN_ALLOW_THREADS in another extension
		LASS_TEST_CHECK_EQUAL(currentThreadStateID(), 0u);
		{
			EnsureThreadState ts4;
			LASS_TEST_CHECK_EQUAL(currentThreadStateID(), tsID);
		}

		// still detached: PyGILState_Ensure must find the main thread state again.
		LASS_TEST_CHECK_EQUAL(PyGILState_GetThisThreadState(), tstate);

		PyEval_RestoreThread(saved);
	}
	LASS_TEST_CHECK_EQUAL(currentThreadStateID(), tsID);
}



void testPythonThreadStateWorkerThread()
{
	using namespace lass::python;

	initPythonEmbedding();
	EnsureThreadState ts;
	num::Tuint64 tsID = currentThreadStateID();
	LASS_TEST_CHECK(tsID != 0u);

	// we init all the output variables with tsID, as that's the one value it can't be
	num::Tuint64 tsID0 = tsID;
	num::Tuint64 tsID1a = tsID;
	num::Tuint64 tsID2 = tsID;
	num::Tuint64 tsID1b = tsID;
	num::Tuint64 tsID1c = tsID;
	num::Tuint64 tsID3a = tsID;
	num::Tuint64 tsID3b = tsID;
	num::Tuint64 tsID0b = tsID;
	num::Tuint64 tsID4 = tsID;
	bool beenHere = false;

	{
		std::thread worker([&]()
		{
			tsID0 = currentThreadStateID(); // no thread-state
			{
				EnsureThreadState ts1;
				tsID1a = currentThreadStateID();
				{
					EnsureThreadState ts2;
					tsID2 = currentThreadStateID();
				}
				tsID1b = currentThreadStateID();
				{
					DetachThreadState detach2;
					tsID3a = currentThreadStateID();
					EnsureThreadState ts3;
					tsID3b = currentThreadStateID();
				}
				tsID1c = currentThreadStateID();
			}
			tsID0b = currentThreadStateID(); // no thread-state
			EnsureThreadState ts4;
			tsID4 = currentThreadStateID(); // new thread-state != ts1
			beenHere = true;
		});

		DetachThreadState detach; // with the GIL, the worker would block forever otherwise
		worker.join();
	}

	LASS_TEST_CHECK(beenHere);
	LASS_TEST_CHECK_EQUAL(tsID0, 0u);
	LASS_TEST_CHECK(tsID1a != 0 && tsID1a != tsID);
	LASS_TEST_CHECK_EQUAL(tsID2, tsID1a);
	LASS_TEST_CHECK_EQUAL(tsID1b, tsID1a);
	LASS_TEST_CHECK_EQUAL(tsID1c, tsID1a);
	LASS_TEST_CHECK_EQUAL(tsID3a, 0u);
	LASS_TEST_CHECK_EQUAL(tsID3b, tsID1a);
	LASS_TEST_CHECK_EQUAL(tsID0b, 0u);
	LASS_TEST_CHECK(tsID4 != 0 && tsID4 != tsID && tsID4 != tsID1a);
}


#if LASS_PYTHON_FAST_TSTATE_CHECK && defined(NDEBUG)
namespace
{
	template <size_t n, typename Func>
	double measureFunc(Func func)
	{
		using steady_clock = std::chrono::steady_clock;
		using nanoseconds = std::chrono::duration<double, std::nano>;

		const auto start = steady_clock::now();
		for (size_t i = 0; i < n; ++i)
		{
			func();
		}
		const auto stop = steady_clock::now();
		const nanoseconds delta = std::chrono::duration_cast<nanoseconds>(stop - start);
		return delta.count() / static_cast<double>(n);
	}

	std::pair<double, double> measurePaths()
	{
		constexpr size_t n = 1'000'000;
		constexpr size_t m = 9;

		auto baseline = [] { auto state = PyGILState_Ensure(); PyGILState_Release(state); };
		auto testPath = [] { lass::python::EnsureThreadState nested; };

		std::vector<double> timesBaseline;
		std::vector<double> timesTestPath;
		for (size_t k = 0; k < m; ++k)
		{
			double tBaseline = measureFunc<n>(baseline);
			double tTestPath = measureFunc<n>(testPath);
			LASS_COUT << "iteration " << k << ": base=" << tBaseline << "ns, test=" << tTestPath << "ns\n";
			timesBaseline.push_back(tBaseline);
			timesTestPath.push_back(tTestPath);
		}

		std::sort(timesBaseline.begin(), timesBaseline.end());
		std::sort(timesTestPath.begin(), timesTestPath.end());

		double bestBaseline = timesBaseline.front();
		double bestTestPath = timesTestPath.front();
		double worstBaseline = timesBaseline.back();
		double worstTestPath = timesTestPath.back();
		double medianBaseline = timesBaseline[timesBaseline.size() / 2];
		double medianTestPath = timesTestPath[timesTestPath.size() / 2];

		LASS_COUT << "Baseline: best=" << bestBaseline << "ns, median=" << medianBaseline << "ns, worst=" << worstBaseline << "ns\n";
		LASS_COUT << "TestPath: best=" << bestTestPath << "ns, median=" << medianTestPath << "ns, worst=" << worstTestPath << "ns\n";

		return std::make_pair(bestBaseline, bestTestPath);
	}
}

void testPythonThreadStatePerf()
{
	using namespace lass::python;

	initPythonEmbedding();
	EnsureThreadState ts;

	LASS_COUT << "--- Nested calls\n";
	{
		auto [bestBaseline, bestTestPath] = measurePaths();
		LASS_TEST_CHECK(bestTestPath * 1.5 < bestBaseline);
	}

	LASS_COUT << "--- Unnested calls\n";
	{
		DetachThreadState detach;
		auto [bestBaseline, bestTestPath] = measurePaths();
		LASS_TEST_CHECK(bestTestPath <= bestBaseline * 1.1);
	}
}

#endif


TUnitTest test_python_thread_state()
{
	return TUnitTest
	{
		LASS_TEST_CASE(testPythonThreadStateMainThread),
		LASS_TEST_CASE(testPythonThreadStateWorkerThread),
#if LASS_PYTHON_FAST_TSTATE_CHECK && defined(NDEBUG)
		LASS_TEST_CASE(testPythonThreadStatePerf),
#endif
	};
}

}



// EOF
