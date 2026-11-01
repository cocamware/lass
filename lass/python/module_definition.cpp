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
#include "module_definition.h"
#include "enum_definition.h"
#include "utilities.h"

namespace
{

#if LASS_PY_VERSION_FLOOR >= 0x030f0000 // >= 3.15
// Python 3.15 renumbered the module slots, except when targeting an older Stable ABI
constexpr int SLOT_ID_MULTIPLE_INTERPRETERS = Py_mod_multiple_interpreters;
constexpr int SLOT_ID_GIL = Py_mod_gil;
#else
constexpr int SLOT_ID_MULTIPLE_INTERPRETERS = 3;
constexpr int SLOT_ID_GIL = 4;
#endif

constexpr void* MULTIPLE_INTERPRETERS_NOT_SUPPORTED = 0;
constexpr void* GIL_USED = 0;

#if LASS_PY_VERSION_FLOOR >= 0x030c0000 // >= 3.12
	static_assert(SLOT_ID_MULTIPLE_INTERPRETERS == Py_mod_multiple_interpreters);
	static_assert(MULTIPLE_INTERPRETERS_NOT_SUPPORTED == Py_MOD_MULTIPLE_INTERPRETERS_NOT_SUPPORTED);
#endif
#if LASS_PY_VERSION_FLOOR >= 0x030d0000 // >= 3.13
	static_assert(SLOT_ID_GIL == Py_mod_gil);
	static_assert(GIL_USED == Py_MOD_GIL_USED);
#endif

}


namespace lass
{
namespace python
{

ModuleDefinition::ModuleDefinition(const char* name, const char* doc):
	PyModuleDef{
		PyModuleDef_HEAD_INIT,
		0, /* m_name */
		0, /* m_doc */
		0, /* m_size */
		0, /* m_methods */
		0, /* m_reload */
		0, /* m_traverse */
		0, /* m_clear */
		0, /* m_free */
	},
	slots_({ { 0, nullptr } }),
	module_(0),
	isInitialized_(false)
{
#ifdef LASS_PY_LIMITED_API
	unsigned long pyVersion = runtimeVersion();
#else
	unsigned long pyVersion = LASS_PY_VERSION_FLOOR;
#endif

	setSlot(Py_mod_create, reinterpret_cast<void*>(&ModuleDefinition::create));
	setSlot(Py_mod_exec, reinterpret_cast<void*>(&ModuleDefinition::exec));
	if (pyVersion >= 0x030c0000) // >= 3.12
	{
		setSlot(SLOT_ID_MULTIPLE_INTERPRETERS, MULTIPLE_INTERPRETERS_NOT_SUPPORTED);
	}
	if (pyVersion >= 0x030d0000) // >= 3.13
	{
		setSlot(SLOT_ID_GIL, GIL_USED);
	}

	setName(name);
	setDoc(doc);
}

namespace experimental
{
	typedef std::unique_ptr<char[]> TScopedCString;
	void assignScopedCString(TScopedCString& out, const char* in)
	{
		if (in)
		{
			const size_t n = strlen(in) + 1;
			TScopedCString temp(new char[n]);
			memcpy(temp.get(), in, n);
			out.swap(temp);
		}
		else
		{
			out.reset();
		}
	}
}

void ModuleDefinition::setName(const char* name)
{
	LASS_ASSERT(!isInitialized_);
	experimental::assignScopedCString(name_, name);
}

void ModuleDefinition::setDoc(const char* doc)
{
	LASS_ASSERT(!isInitialized_);
	experimental::assignScopedCString(doc_, doc);
}

/** callback called at start of module injection
 */
void ModuleDefinition::setPreInject(const TPreInject& callback)
{
	preInject_ = callback;
}

/** callback called at end of module injection, with module as parameter
 */
void ModuleDefinition::setPostInject(const TPostInject& callback)
{
	postInject_ = callback;
}

void ModuleDefinition::enableFreeThreadingSupport([[maybe_unused]] bool supportFreeThreading)
{
#ifdef Py_GIL_DISABLED
	setSlot(Py_mod_gil, supportFreeThreading ? Py_MOD_GIL_NOT_USED : Py_MOD_GIL_USED);
#endif
}

/** new-style class addition.
 *
 *  This function adds a class definition to a table that will be injected when the module is.
 */
void ModuleDefinition::addClass(impl::ClassDefinition& classDef)
{
	LASS_ASSERT(!isInitialized_);
	classes_.push_back(&classDef);
}

void ModuleDefinition::addEnum(EnumDefinitionBase* enumDef)
{
	LASS_ASSERT(!isInitialized_);
	enums_.push_back(enumDef);
}

void ModuleDefinition::addObject(PyObject* object, const char* name)
{
	LASS_ASSERT(!isInitialized_);
	NamedObject *tempObject = new NamedObject;
	experimental::assignScopedCString(tempObject->name, name);
	tempObject->object = object;
	objects_.push_back(tempObject);
}

void ModuleDefinition::addLong(long object, const char* name)
{
	LASS_ASSERT(!isInitialized_);
	LongObject *tempObject = new LongObject;
	experimental::assignScopedCString(tempObject->name, name);
	tempObject->object = object;
	longObjects_.push_back(tempObject);
}

void ModuleDefinition::addString(const char* object, const char* name)
{
	LASS_ASSERT(!isInitialized_);
	StringObject* tempObject = new StringObject;
	experimental::assignScopedCString(tempObject->name, name);
	experimental::assignScopedCString(tempObject->object, object);
	stringObjects_.push_back(tempObject);
}


void ModuleDefinition::addFunctionDispatcher(
		PyCFunction dispatcher, const char* name, const char* doc, PyCFunction& overloadChain)
{
	TMethods::iterator i = ::std::find_if(methods_.begin(), methods_.end(), impl::NamePredicate(name));
	if (i == methods_.end())
	{
		methods_.push_back(impl::createPyMethodDef(name, dispatcher, METH_VARARGS , doc));
		overloadChain = 0;
	}
	else
	{
		overloadChain = i->ml_meth;
		i->ml_meth = dispatcher;
	};
}


void ModuleDefinition::injectLong(const char* name, long value)
{
	LASS_ENFORCE_POINTER(module_);
	PyModule_AddIntConstant(module_, name, value);
}


void ModuleDefinition::injectString(const char* name, const char* value)
{
	LASS_ENFORCE_POINTER(module_);
	PyModule_AddStringConstant(module_, name, value);
}


/** old-style class injection.
 *
 *  This function can injects a class in an already-injected module
 *  @deprecated
 */
bool ModuleDefinition::injectClass(impl::ClassDefinition& classDef)
{
	LASS_ENFORCE_POINTER(module_);
	const char* shortName = classDef.name(); // finalizePyType will expand tp_name with module name.
	PyObject* type = classDef.freezeDefinition(module_);
	return PyModule_AddObjectRef(module_, const_cast<char*>(shortName), type) == 0;
}



PyObject* ModuleDefinition::inject()
{
	PyObject* defObj = freezeDefinition();
	if (!defObj)
	{
		return nullptr;
	}
	LASS_ASSERT(static_cast<void*>(defObj) == static_cast<void*>(this));

	// create a dummy spec that contains just the name.
	TPyObjPtr spec(PyModule_New("__spec__"));
	if (!spec || PyModule_AddStringConstant(spec.get(), "name", m_name))
	{
		return nullptr;
	}

	PyObject* mod = PyModule_FromDefAndSpec(this, spec.get());

	if (!mod || PyModule_ExecDef(mod, this) != 0)
	{
		Py_XDECREF(mod);
		return nullptr;
	}

	return mod;
}


PyObject* ModuleDefinition::freezeDefinition()
{
	if (!name_.get())
	{
		// if isInitialized_, then m_name is now corrupted.
		PyErr_BadInternalCall();
		return nullptr;
	}

	if (!isInitialized_)
	{
		if (methods_.empty() || methods_.back().ml_meth != nullptr)
		{
			methods_.push_back(impl::createPyMethodDef(nullptr, nullptr, 0, nullptr));
		}

		Py_Initialize();

		preInject_();

		m_name = name_.get();
		m_doc = doc_.get();
		m_methods = &methods_[0];
		m_slots = &slots_[0];

		isInitialized_ = true;
	}
	
	PyObject* defObj = PyModuleDef_Init(this); // this is fine to call multiple times

	// double-check that we can cast back to our ModuleDefinition
	if (static_cast<void*>(defObj) != static_cast<void*>(this))
	{
		PyErr_SetString(PyExc_AssertionError, "Unexpected address returned by PyModuleDef_Init");
		return nullptr;
	}

	return defObj;
}


void ModuleDefinition::setSlot(TSlotID slotId, void* value)
{
	LASS_ENFORCE(!isInitialized_);
	LASS_ENFORCE(slotId > 0);
	LASS_ASSERT(!slots_.empty() && slots_.back().slot == 0);
	TSlots::iterator i = std::lower_bound(slots_.begin(), slots_.end() - 1, slotId, [](const PyModuleDef_Slot& a, TSlotID b) { return a.slot < b; });
	if (i != slots_.end() && i->slot == slotId)
	{
		i->value = value;
	}
	else
	{
		PyModuleDef_Slot slot = { slotId, value };
		slots_.insert(i, slot);
	}
}


int ModuleDefinition::execute(PyObject* module)
{
	LASS_ENFORCE(module == module_);

	for (auto def: classes_)
	{
		if (!injectClass(*def))
		{
			return -1;
		}
	}
	for (auto def: enums_)
	{
		PyObject* enumType = def->freezeDefinition(name_.get(), nullptr);
		if (PyModule_AddObjectRef(module, def->name(), enumType) != 0)
		{
			return -1;
		}
	}
	for (TObjects::const_iterator obj = objects_.begin(); obj != objects_.end(); ++obj)
	{
		PyModule_AddObject(module, (*obj)->name.get(), (*obj)->object);
	}
	for (TLongObjects::const_iterator obj = longObjects_.begin(); obj != longObjects_.end(); ++obj)
	{
		if (PyModule_AddIntConstant(module, (*obj)->name.get(), (*obj)->object) != 0)
		{
			return -1;
		}
	}
	for (TStringObjects::const_iterator obj = stringObjects_.begin(); obj != stringObjects_.end(); ++obj)
	{
		if (PyModule_AddStringConstant(module, (*obj)->name.get(), (*obj)->object.get()) != 0)
		{
			return -1;
		}
	}
	postInject_(module);

	return 0;
}



PyObject* ModuleDefinition::create(PyObject* spec, PyModuleDef* def)
{
	if (!def || !spec)
	{
		PyErr_BadInternalCall();
		return nullptr;
	}
	ModuleDefinition* self = static_cast<ModuleDefinition*>(def);

	if (self->module_)
	{
		Py_INCREF(self->module_);
		return self->module_;
	}

	TPyObjPtr name(PyObject_GetAttrString(spec, "name"));
	if (!name)
	{
		return nullptr;
	}

	return PyModule_NewObject(name.get());
}


int ModuleDefinition::exec(PyObject* module)
{
	if (!module)
	{
		PyErr_BadInternalCall();
		return -1;
	}
	PyModuleDef* def = PyModule_GetDef(module);
	if (!def)
	{
		PyErr_BadInternalCall();
		return -1;
	}
	ModuleDefinition* self = static_cast<ModuleDefinition*>(def);
	if (self->module_ == module)
	{
		return 0; // we've already been here, no more executes!
	}

	// Store strong reference to reuse on next import, just like single-phase import
	// But also for injectClass, injectLong and injectString calls in postInject.
	self->module_ = module;
	Py_INCREF(self->module_);

	try
	{
		if (self->execute(module) == 0)
		{
			return 0;
		}
	}
	catch (const ::std::exception&)
	{
		::lass::python::impl::handleException(std::current_exception());
	}

	// execute returned non-zero, or exception was thrown
	Py_DECREF(self->module_);
	self->module_ = nullptr;

	chainErrFormat(PyExc_ImportError, "Failed to import '%s'", self->name_.get());
	return -1;
}


}
}

// EOF
