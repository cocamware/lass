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
 *	Copyright (C) 2004-2026 the Initial Developer.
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

#ifndef LASS_GUARDIAN_OF_INCLUSION_PYTHON_GIL_H
#define LASS_GUARDIAN_OF_INCLUSION_PYTHON_GIL_H

#include "python_common.h"
#include "../util/non_copyable.h"

#include <type_traits>

#if !defined(LASS_PY_LIMITED_API) && LASS_PY_VERSION_FLOOR >= 0x030c0000 // >= 3.12
#	define LASS_PYTHON_FAST_TSTATE_CHECK 1
#endif

namespace lass
{
namespace python
{

/** @defgroup PythonThreadState Python Thread State and GIL
 *
 *  @ingroup Python
 */

/** @class lass::python::EnsureThreadState
 *  @brief Ensure a `PyThreadState` is attached to the current thread, and the GIL is acquired
 *         (if enabled).
 *
 *  Ensures that a valid `PyThreadState` is attached to the current thread, and that the Global
 *  Interpreter Lock (GIL) is acquired if enabled, so that it's safe to make Python C-API calls for
 *  the duration of its scope. At the end of its scope, the previous state is restored.
 *
 *  This class replaces the deprecated LockGIL with a more suitable name, as it's no longer
 *  acquiring the GIL in free-threaded interpreters. Its function remains to ensure a valid
 *  `PyThreadState` is attached to the current thread before making any Python C-API calls.
 *
 *  @note Even when you're using a free-threaded Python interpreter without GIL, you **still**
 *        need to use this class to ensure a valid `PyThreadState` is attached to the current
 *        thread before making Python C-API calls. You need to place it in _exactly_ the same
 *        locations where you would have locked the GIL (with LockGIL). And there's still the
 *        possibility that the GIL gets enabled when importing an extension module that requires it.
 *
 *  @warning In free-threaded Python builds, EnsureThreadState does not give you mutual exclusion.
 *           Multiple C++ threads can simultaneously have a PyThreadState attached. If you used to
 *           rely on the GIL to synchronize access, you will now need to roll your own.
 *
 *  ### Nesting Multiple EnsureThreadState Scopes
 *
 *  It's safe to nest multiple EnsureThreadState scopes. If the current thread already has a valid
 *  `PyThreadState`, it's a no-op: there will be no change to the thread state or GIL, and the
 *  destructor will also be a no-op.
 *
 *  @ingroup PythonThreadState
 */
class EnsureThreadState: public util::NonCopyable
{
public:
	/** Ensure a `PyThreadState` is attached to the current thread.
	 *
	 *  If no thread state is currently attached, it will attach one to the current thread. If it
	 *  can reuse a suitable detached thread state, it will do so. Otherwise, it will create a new
	 *  temporary thread state for the duration of the scope.
	 *
	 *  If the GIL is enabled, it will be acquired for the duration of the scope.
	 *
	 *  If there's already an attached thread state, this will be a no-op.
	 *
	 *  @post A valid `PyThreadState` is attached to the current thread, and the GIL is acquired
	 *        (if enabled).
	 */
	EnsureThreadState():
#ifdef LASS_PYTHON_FAST_TSTATE_CHECK
		state_(hasAttachedThreadState() ? noop_ : static_cast<TState>(PyGILState_Ensure()))
#else
		state_(PyGILState_Ensure())
#endif
	{
	}

	/** Restore the state from before the constructor.
	 *
	 *  @pre The `PyThreadState` attached in the constructor is (still) attached to the current
	 *       thread.
	 *
	 *  @post The state before creating the EnsureThreadState object is restored:
	 *        - If no `PyThreadState` was attached before, there will no longer be any thread state
	 *          attached, and the GIL will be released (if enabled).
	 *        - If a `PyThreadState` was attached before, then that thread state will still be
	 *          attached to the current thread, and the GIL will be held by that thread state
	 *          (if enabled).
	 */
	~EnsureThreadState()
	{
		if (state_ != noop_)
		{
			PyGILState_Release(static_cast<PyGILState_STATE>(state_));
		}
	}
private:

	using TState = std::underlying_type_t<PyGILState_STATE>;

#ifdef LASS_PYTHON_FAST_TSTATE_CHECK
	static bool hasAttachedThreadState()
	{
#	if LASS_PY_VERSION_FLOOR >= 0x030d0000
		return PyThreadState_GetUnchecked() != nullptr;
#	else
		return _PyThreadState_UncheckedGet() != nullptr;
#	endif
	}
#endif

	static constexpr TState noop_ = static_cast<TState>(-1);
	static_assert(noop_ != PyGILState_LOCKED && noop_ != PyGILState_UNLOCKED);

	TState state_;
};



/** Detach the `PyThreadState` and release the GIL (if it was acquired).
 *
 *  This class saves the current thread state and releases the GIL for the duration of its scope.
 *  At the end of its scope, the saved thread state is restored and the GIL is reacquired if it
 *  was held before.
 *
 *  @warning DetachThreadState is _not_ reentrant. It's not safe to use this when no thread state
 *           is currently attached to the thread.
 *
 *  @ingroup PythonThreadState
 */
class DetachThreadState: public util::NonCopyable
{
public:
	/** Save the current thread state and release the GIL for the scope.
	 *
	 *  @pre A `PyThreadState` is currently attached to the thread.
	 *
	 *  @post No `PyThreadState` is attached to the current thread, and the GIL is released
	 *        (if enabled).
	 */
	DetachThreadState():
		tstate_(PyEval_SaveThread())
	{
	}

	/** Restore the saved thread state and reacquire the GIL.
	 *
	 *  @pre No `PyThreadState` is currently attached to the thread.
	 *
	 *  @post The saved thread state is reattached to the current thread, and the GIL is acquired
	 *        (if enabled).
	 */
	~DetachThreadState()
	{
		PyEval_RestoreThread(tstate_);
	}
private:
	PyThreadState* tstate_;
};



/** Deprecated alias for EnsureThreadState.
 *
 *  @deprecated Use EnsureThreadState instead.
 *  @ingroup PythonThreadState
 */
using LockGIL = EnsureThreadState;



/** Deprecated alias for DetachThreadState.
 *
 *  @deprecated Use DetachThreadState instead.
 *  @ingroup PythonThreadState
 */
using UnblockThreads = DetachThreadState;


}
}

#endif

// EOF
