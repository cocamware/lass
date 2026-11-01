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
#include "pyshadow_object.h"

namespace lass
{
namespace python
{
namespace impl
{

namespace
{

ShadowBaseCommon* tryIncRef(ShadowBaseCommon* obj)
{
#ifdef Py_GIL_DISABLED
	return PyUnstable_TryIncRef(obj) ? obj : nullptr;
#else
	if (Py_REFCNT(obj) > 0)
	{
		Py_INCREF(obj);
		return obj;
	}
	return nullptr;
#endif
}

void enableTryIncRef([[maybe_unused]] impl::ShadowBaseCommon* obj)
{
#ifdef Py_GIL_DISABLED
	PyUnstable_EnableTryIncRef(obj);
#endif
}

}



ShadowBaseCommon::ShadowBaseCommon()
{
}

ShadowBaseCommon::~ShadowBaseCommon()
{
}


TPyObjPtr ShadowBaseCommon::findShadowObject(TShadoweeID shadoweeID, ShadoweeConstness constness)
{
	if (!shadoweeID)
	{
		return TPyObjPtr();
	}
	Cache& c = cache();
#ifdef Py_GIL_DISABLED
	std::lock_guard lock(c.mutex);
#endif
	auto i = c.map.find(TCacheKey(shadoweeID, constness));
	if (i == c.map.end())
	{
		return TPyObjPtr();
	}
	return TPyObjPtr(tryIncRef(i->second));
}


ShadowBaseCommon*
ShadowBaseCommon::registerShadowee(TShadoweeID shadoweeID, ShadoweeConstness constness)
{
	if (!shadoweeID)
	{
		return nullptr;
	}
	Cache& c = cache();
#ifdef Py_GIL_DISABLED
	std::lock_guard lock(c.mutex);
#endif
	auto [i, inserted] = c.map.try_emplace(TCacheKey(shadoweeID, constness), this);
	if (!inserted)
	{
		// there's (already) another shadow class registered for the same shadowee. but is it still alive?
		LASS_ENFORCE(i->second != this);
		if (auto other = tryIncRef(i->second))
		{
			return other;  // yes, keep other
		}
		else
		{
			i->second = this;  // the other is dying, replace it
		}
	}
	LASS_ASSERT(i->second == this);
	enableTryIncRef(i->second);
	return nullptr;  // this one has been registered
}


void ShadowBaseCommon::unregisterShadowee(TShadoweeID shadoweeID, ShadoweeConstness constness)
{
	if (!shadoweeID)
	{
		return;
	}
	Cache& c = cache();
#ifdef Py_GIL_DISABLED
	std::lock_guard lock(c.mutex);
#endif
	auto i = c.map.find(TCacheKey(shadoweeID, constness));
	if(i != c.map.end() && i->second == this)
	{
		c.map.erase(i);
	}
}


ShadowBaseCommon::Cache& ShadowBaseCommon::cache()
{
	static Cache* cache_ = new Cache;
	return *cache_;
}

}

}

}

// EOF
