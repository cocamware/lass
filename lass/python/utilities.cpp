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

#include "python_common.h"
#include "utilities.h"
#include "exception.h"
#include "pyobject_plus.h"

#include <cstdio>

namespace lass
{
namespace python
{
namespace impl
{

TPyObjPtr runString(const char *code, int start)
{
	EnsureThreadState ts;
	const TPyObjPtr dict = globals();
	const TPyObjPtr codeObj(PY_ENFORCE_POINTER(Py_CompileString(code, "<string>", start)));
	const TPyObjPtr result(PY_ENFORCE_POINTER(PyEval_EvalCode(codeObj.get(), dict.get(), dict.get())));
	return result;
}

}

/** @ingroup Python
 *  @brief retrieve pointer to PyObject by its name in the script.
 *  @return 
 *	new reference to PyObject @a iName or NULL if 
 *	@a iName does not exist (_without_ setting an exception!)
 */
TPyObjPtr getPyObjectByName(const std::string& iName)
{
	EnsureThreadState ts;
	const TPyObjPtr dict = globals();
	const TPyObjPtr key(PY_ENFORCE_POINTER(pyBuildSimpleObject(iName)));
#if LASS_PY_VERSION_FLOOR >= 0x030d0000 // >= 3.13
	PyObject* obj = nullptr;
	int r = PyDict_GetItemRef(dict.get(), key.get(), &obj);
	const TPyObjPtr object(obj);
	if (r == -1)
	{
		PyErr_Clear();
	}
	return object;
#else
	PyObject* const object = PyDict_GetItem(dict.get(), key.get());
	return fromNakedToSharedPtrCast<PyObject>(object);
#endif
}



/** @ingroup Python
 */
TPyObjPtr globals()
{
	EnsureThreadState ts;
#if LASS_PY_VERSION_FLOOR >= 0x030d0000 // >= 3.13
	TPyObjPtr mod(PY_ENFORCE_POINTER(PyImport_AddModuleRef("__main__"))); // new ref
	PyObject* const module = mod.get();
#else
	PyObject* const module = PY_ENFORCE_POINTER(PyImport_AddModule("__main__")); // borrowed
#endif
	PyObject* const dict = PY_ENFORCE_POINTER(PyModule_GetDict(module));
	return fromNakedToSharedPtrCast<PyObject>(dict);
}



/** @ingroup Python
 */
void execute(const std::string& code)
{
	execute(code.c_str());
}



/** @ingroup Python
 */
void execute(const char* code)
{
	impl::runString(code, Py_file_input);
}



/** @ingroup Python
 */
TPyObjPtr evaluate(const std::string& code)
{
	return evaluate(code.c_str());
}



/** @ingroup Python
 */
TPyObjPtr evaluate(const char* code)
{
	return impl::runString(code, Py_eval_input);
}



/** os.environ[key] = value
 *  @ingroup Python
 */
void putenv(const std::string& key, const std::string& value)
{
	putenv(key.c_str(), value.c_str());
}



/** os.environ[key] = value
 *  @ingroup Python
 */
void putenv(const char* key, const char* value)
{
	EnsureThreadState ts;
	const TPyObjPtr item(PY_ENFORCE_POINTER(pyBuildSimpleObject(value)));
	const TPyObjPtr os(PY_ENFORCE_POINTER(PyImport_ImportModule("os")));
	const TPyObjPtr os_environ(PY_ENFORCE_POINTER(PyObject_GetAttrString(os.get(), "environ")));
	PY_ENFORCE_ZERO(PyMapping_SetItemString(os_environ.get(), key, item.get()));
}


/** Return the runtime Python interpreter version
 * 
 *  It's encoded in a single integer, just like `PY_VERSION_HEX` and `Py_Version`.
 * 
 *  @note When building for Python 3.10 (or Stable ABI 3.10), this will only encode the major and minor version of the
 *        runtime interpreter. The lower 16 bits will be blank. But that is still sufficient to compare it to versions
 *        like `0x030b0000`
 * 
 *  @par Example
 *  ```cpp
 *  if (lass::python::runtimeVersion() < 0x030b0000) // < 3.11
 *  {
 *      if (boundary != FlagBoundary::Keep)
 *      {
 *          PyErr_SetString(PyExc_ValueError, "FlagBoundary other than KEEP is only supported on Python 3.11 and later");
 *          return TPyObjPtr();
 *      }
 *  }
 *  ```
 *
 *  @ingroup Python
 */
unsigned long runtimeVersion()
{
#if LASS_PY_VERSION_FLOOR < 0x030b0000 // < 3.11
	static const unsigned long version = []() {
		unsigned long major = 0;
		unsigned long minor = 0;
#	if LASS_PLATFORM_TYPE == LASS_PLATFORM_TYPE_WIN32
		::sscanf_s(Py_GetVersion(), "%lu.%lu", &major, &minor);
#	else
		std::sscanf(Py_GetVersion(), "%lu.%lu", &major, &minor);
#	endif
		return ((major & 0xff) << 24) | ((minor & 0xff) << 16);
	}();
	return version;
#else
	return Py_Version;
#endif
}

}
}

// EOF
