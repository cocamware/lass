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

#ifndef LASS_GUARDIAN_OF_INCLUSION_UTIL_PYOBJECT_CALL_INL
#define LASS_GUARDIAN_OF_INCLUSION_UTIL_PYOBJECT_CALL_INL

#include "python_common.h"
#include "pyobject_plus.h"
#include "py_tuple.h"
#include "pyshadow_object.h"
#include "argument_traits.h"
#include "exception.h"
#include "gil.h"
#include "../util/call_traits.h"
#include "../meta/if.h"
#include "../meta/select.h"
#include "../meta/wrap.h"
#include "../meta/type_list.h"
#include "../meta/type_tuple.h"
#include "../meta/is_const.h"


#if LASS_COMPILER_TYPE == LASS_COMPILER_TYPE_MSVC
#	pragma warning(push)
#	pragma warning(disable: 4267) // conversion from 'size_t' to 'unsigned int', possible loss of data
#endif

namespace lass
{
namespace python
{
namespace impl
{

/** @internal
 *  True if std::function's deduction guide applies to T: a function pointer, or a class with
 *  exactly one non-template, non-overloaded operator().
 */
template <typename T, typename Enable = void> 
struct IsStdFunctionWrappable: public std::false_type {};

template <typename T>
struct IsStdFunctionWrappable<T, std::void_t<decltype(std::function{ std::declval<const T&>() })>>: public std::true_type {};


template <typename T>
struct StdFunctionArity;

template <typename R, typename... P>
struct StdFunctionArity< std::function<R(P...)> >: public std::integral_constant<size_t, sizeof...(P)> {};


// --- actual callers ------------------------------------------------------------------------------

/** calls the actual function with provided parameters, and returns result as a PyObject pointer.
 */
template <typename R>
struct Caller
{
	// free function

	template <typename Function>
	static PyObject* callFunction( Function function )
	{
		try
		{
			DetachThreadState detach;
			return pyBuildSimpleObject( function() );
		}
		LASS_PYTHON_CATCH_AND_RETURN
	};

	template <typename Function, typename... P>
	static PyObject* callFunction(Function function, P&&... p)
	{
		try
		{
			DetachThreadState detach;
			return pyBuildSimpleObject(function(std::forward<P>(p)...));
		}
		LASS_PYTHON_CATCH_AND_RETURN
	}

	// method

	template <typename CppClassRef, typename Method>
	static PyObject* callMethod( CppClassRef object, Method method )
	{
		try
		{
			DetachThreadState detach;
			return pyBuildSimpleObject( (object.*method)() );
		}
		LASS_PYTHON_CATCH_AND_RETURN
	};

	template <typename CppClassRef, typename Method, typename... P>
	static PyObject* callMethod(CppClassRef object, Method method, P&&... p)
	{
		try
		{
			DetachThreadState detach;
			return pyBuildSimpleObject((object.*method)(std::forward<P>(p)...));
		}
		LASS_PYTHON_CATCH_AND_RETURN
	}
};

/** specialisation for functions without return value, calls function and returns Py_None.
 */
template <>
struct Caller<void>
{
	// free functions

	template <typename Function>
	static PyObject* callFunction( Function function )
	{
		try
		{
			DetachThreadState detach;
			function();
		}
		LASS_PYTHON_CATCH_AND_RETURN
		Py_RETURN_NONE;
	};

	template <typename Function, typename... P>
	static PyObject* callFunction(Function function, P&&... p)
	{
		try
		{
			DetachThreadState detach;
			function(std::forward<P>(p)...);
		}
		LASS_PYTHON_CATCH_AND_RETURN
			Py_RETURN_NONE;
	}

	// methods

	template <typename CppClassRef, typename Method>
	static PyObject* callMethod( CppClassRef object, Method method )
	{
		try
		{
			DetachThreadState detach;
			(object.*method)();
		}
		LASS_PYTHON_CATCH_AND_RETURN
		Py_RETURN_NONE;
	};

	template <typename CppClassRef, typename Method, typename... P>
	static PyObject* callMethod( CppClassRef object, Method method, P&&... p)
	{
		try
		{
			DetachThreadState detach;
			(object.*method)(std::forward<P>(p)...);
		}
		LASS_PYTHON_CATCH_AND_RETURN
		Py_RETURN_NONE;
	}
};



// --- free functions ------------------------------------------------------------------------------

/** calls C++ function without arguments
 */
template <typename R>
PyObject* callFunction( PyObject* args, R (*function)() )
{
	typedef R(*TFunction)();
	if( decodeTuple(args) != 0 )
	{
		return 0;
	}
	return Caller<R>::template callFunction<TFunction>( function );
}
$[
/** calls C++ function with $x arguments, translated from python arguments
 */
template <typename R, $(typename P$x)$>
PyObject* callFunction( PyObject* args, R (*function)($(P$x)$) )
{
	typedef R (*TFunction)($(P$x)$);
	$(typedef ArgumentTraits<P$x> TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x = S$x();
	)$
	if( decodeTuple<$(S$x)$>( args, $(p$x)$ ) != 0 )
	{
		return 0;
	}
	return Caller<R>::template callFunction<TFunction>(
		function, $(TArg$x::arg(p$x))$ );
}
]$

/** calls std::function without arguments
 */
template <typename R>
PyObject* callFunction( PyObject* args, std::function<R()> function )
{
	typedef std::function<R()> TFunction;
	if( decodeTuple(args) != 0 )
	{
		return 0;
	}
	return Caller<R>::template callFunction<TFunction>( function );
}
$[
/** calls std::function with $x arguments, translated from python arguments
 */
template <typename R, $(typename P$x)$>
PyObject* callFunction( PyObject* args, std::function<R($(P$x)$)> function )
{
	typedef std::function<R($(P$x)$)> TFunction;
	$(typedef ArgumentTraits<P$x> TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x = S$x();
	)$
	if( decodeTuple<$(S$x)$>( args, $(p$x)$ ) != 0 )
	{
		return 0;
	}
	return Caller<R>::template callFunction<TFunction>(
		function, $(TArg$x::arg(p$x))$ );
}
]$

/** calls arbitrary callables (lambda expressions, util::Callback*, ...)
 */
template <typename FunctionType>
PyObject* callFunction( PyObject* args, const FunctionType& function )
{
	static_assert(IsStdFunctionWrappable<FunctionType>::value, "not a callable std::function can wrap");
	using TFunction = decltype(std::function{ function });
	constexpr size_t maxArity = $x;
	static_assert(StdFunctionArity<TFunction>::value <= maxArity, "callable has too many parameters");
	return callFunction(args, TFunction { function });
}



// --- methods -------------------------------------------------------------------------------------

template <typename ShadowTraits>
struct CallMethod
{
	// non const methods

	/** call non const method without arguments
	 */
	template <typename C, typename R>
	static PyObject* call( PyObject* args, PyObject* object, R (C::*method)() )
	{
		typedef typename ShadowTraits::TCppClass TCppClass;
		typedef typename ShadowTraits::TCppClassPtr TCppClassPtr;
		typedef R (C::*TMethod)();
		TCppClassPtr self;
		if ( ShadowTraits::getObject(object, self) != 0 || decodeTuple(args) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callMethod<TCppClass&, TMethod>(
			*self, method);
		return establishMagicalBackLinks(result, object);
	}
$[
	/** call non const method with $x arguments, translated from python arguments
	 */
	template <typename C, typename R, $(typename P$x)$>
	static PyObject* call( PyObject* args, PyObject* object, R (C::*method)($(P$x)$) )
	{
		typedef typename ShadowTraits::TCppClass TCppClass;
		typedef typename ShadowTraits::TCppClassPtr TCppClassPtr;
		typedef R (C::*TMethod)($(P$x)$);
		TCppClassPtr self;
		$(typedef ArgumentTraits<P$x> TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x;
		)$
		if ( ShadowTraits::getObject(object, self) != 0 || decodeTuple<$(S$x)$>(args, $(p$x)$) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callMethod<TCppClass&, TMethod>(
			*self, method, $(TArg$x::arg(p$x))$ );
		return establishMagicalBackLinks(result, object);
	}
]$

	// const methods

	/** call const method without arguments
	 */
	template <typename C, typename R>
	static PyObject* call( PyObject* args, PyObject* object, R (C::*method)() const )
	{
		typedef typename ShadowTraits::TCppClass TCppClass;
		typedef typename ShadowTraits::TConstCppClassPtr TConstCppClassPtr;
		typedef R (C::*TMethod)() const;
		TConstCppClassPtr self;
		if ( ShadowTraits::getObject(object, self) != 0 || decodeTuple(args) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callMethod<const TCppClass&, TMethod>( 
			*self, method);
		return establishMagicalBackLinks(result, object);
	}
$[
	/** call const method with $x argument, translated from python arguments
	 */
	template <typename C, typename R, $(typename P$x)$>
	static PyObject* call( PyObject* args, PyObject* object, R (C::*method)($(P$x)$) const )
	{
		typedef typename ShadowTraits::TCppClass TCppClass;
		typedef typename ShadowTraits::TConstCppClassPtr TConstCppClassPtr;
		typedef R (C::*TMethod)($(P$x)$) const;
		TConstCppClassPtr self;
		$(typedef ArgumentTraits<P$x> TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x = S$x();
		)$
		if ( ShadowTraits::getObject(object, self) != 0 || decodeTuple<$(S$x)$>(args, $(p$x)$) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callMethod<const TCppClass&, TMethod>(
			*self, method, $(TArg$x::arg(p$x))$ );
		return establishMagicalBackLinks(result, object);
	}
]$
	// "free" methods passing object as first argument

	/** call "free method" without arguments, passing object as first argument
	 */
	template <typename R, typename P0>
	static PyObject* callFree( PyObject* args, PyObject* object, R (*freeMethod)(P0) )
	{
		typedef R (*TFunction)(P0);
		typedef ArgumentTraits<P0> TArg0; typedef typename TArg0::TStorage S0; S0 p0 = S0();
		if ( pyGetSimpleObject(object, p0) != 0 || decodeTuple(args) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callFunction<TFunction>(
			freeMethod, TArg0::arg(p0) );
		return establishMagicalBackLinks(result, object);
	}
$[
	/** call "free method" with $x arguments translated from python arguments, passing object as first argument
	 */
	template <typename R, typename P0, $(typename P$x)$>
	static PyObject* callFree( PyObject* args, PyObject* object, R (*freeMethod)(P0, $(P$x)$) )
	{
		typedef R (*TFunction)(P0, $(P$x)$);
		typedef ArgumentTraits<P0> TArg0; typedef typename TArg0::TStorage S0; S0 p0 = S0();
		$(typedef ArgumentTraits<P$x> TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x = S$x();
		)$
		if ( pyGetSimpleObject(object, p0) != 0 || decodeTuple<$(S$x)$>(args, $(p$x)$) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callFunction<TFunction>(
			freeMethod, TArg0::arg(p0), $(TArg$x::arg(p$x))$ );
		return establishMagicalBackLinks(result, object);
	}
]$

	/** call std::function as "free method" without arguments, passing object as first argument
	 */
	template <typename R, typename P0>
	static PyObject* callFree( PyObject* args, PyObject* object, std::function<R(P0)> freeMethod )
	{
		typedef std::function<R(P0)> TFunction;
		typedef ArgumentTraits<P0> TArg0; typedef typename TArg0::TStorage S0; S0 p0 = S0();
		if ( pyGetSimpleObject(object, p0) != 0 || decodeTuple(args) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callFunction<TFunction>(
			freeMethod, TArg0::arg(p0) );
		return establishMagicalBackLinks(result, object);
	}
$[
	/** call "free method" with $x arguments translated from python arguments, passing object as first argument
	 */
	template <typename R, typename P0, $(typename P$x)$>
	static PyObject* callFree( PyObject* args, PyObject* object, std::function<R(P0, $(P$x)$)> freeMethod )
	{
		typedef std::function<R(P0, $(P$x)$)> TFunction;
		typedef ArgumentTraits<P0> TArg0; typedef typename TArg0::TStorage S0; S0 p0 = S0();
		$(typedef ArgumentTraits<P$x> TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x = S$x();
		)$
		if ( pyGetSimpleObject(object, p0) != 0 || decodeTuple<$(S$x)$>(args, $(p$x)$) != 0 )
		{
			return 0;
		}
		PyObject* result = Caller<R>::template callFunction<TFunction>(
			freeMethod, TArg0::arg(p0), $(TArg$x::arg(p$x))$ );
		return establishMagicalBackLinks(result, object);
	}
]$

	/** calls arbitrary callables (lambda expressions, util::Callback*, ...) as free method
	 * 
	 *  @a object is passed as first argument `self` to @a freeMethod.
	 */
	template <typename FunctionType>
	static PyObject* callFree( PyObject* args, PyObject* object, const FunctionType& freeMethod )
	{
		static_assert(IsStdFunctionWrappable<FunctionType>::value, "not a callable std::function can wrap");
		using TFunction = decltype(std::function{ freeMethod });
		constexpr size_t maxArity = $x + 1;
		static_assert(StdFunctionArity<TFunction>::value <= maxArity, "callable has too many parameters");
		return CallMethod<ShadowTraits>::callFree(args, object, TFunction { freeMethod });
	}

	// member getters and setters

	/** call const getter function.
	 *
	 *  Getters and Setters never release the GIL, as it is assumed they're cheap.
	 */
	template <typename C, typename R>
	static PyObject* get(PyObject* object, R (C::*method)() const)
	{
		typename ShadowTraits::TConstCppClassPtr self;
		if (ShadowTraits::getObject(object, self) != 0)
		{
			return 0;
		}
		try
		{
			PyObject* result = pyBuildSimpleObject(((*self).*method)());
			return establishMagicalBackLinks(result, object);
		}
		LASS_PYTHON_CATCH_AND_RETURN
	}
    
	/** call getter function.
	 *
	 *  Getters and Setters never release the GIL, as it is assumed they're cheap.
	 */
	template <typename C, typename R>
	static PyObject* get(PyObject* object, R (C::*method)())
	{
		typename ShadowTraits::TCppClassPtr self;
		if (ShadowTraits::getObject(object, self) != 0)
		{
			return 0;
		}
		try
		{
			PyObject* result = pyBuildSimpleObject(((*self).*method)());
			return establishMagicalBackLinks(result, object);
		}
		LASS_PYTHON_CATCH_AND_RETURN
	}

	/** call explicit setter function like <tt>void Foo::setBar(const Bar& iBar)</tt>.
	 *
	 *  Getters and Setters never release the GIL, as it is assumed they're cheap.
	 */
	template <typename C, typename P>
	static int set( PyObject* args, PyObject* object, void (C::*method)(P) )
	{
		typename ShadowTraits::TCppClassPtr self;
		typedef ArgumentTraits<P> TArg; typedef typename TArg::TStorage S; S p = S();
		if (ShadowTraits::getObject(object, self) != 0 || pyGetSimpleObject(args, p) != 0)
		{
			return -1;
		}
		try
		{
			((*self).*method)(TArg::arg(p));
		}
		LASS_PYTHON_CATCH_AND_RETURN_EX(-1)
		return 0;
	}

	/** call implicit setter function like <tt>Bar& Foo::bar()</tt>.
	 *
	 *  Getters and Setters never release the GIL, as it is assumed they're cheap.
	 */
	template <typename C, typename P>
	static int set( PyObject* args, PyObject* object, P& (C::*method)() )
	{
		typename ShadowTraits::TCppClassPtr self;
		typedef ArgumentTraits<P> TArg; typedef typename TArg::TStorage S; S p = S();
		if(ShadowTraits::getObject(object, self) != 0 || pyGetSimpleObject(args, p) != 0)
		{
			return -1;
		}
		try
		{
			((*self).*method)() = TArg::arg(p);
		}
		LASS_PYTHON_CATCH_AND_RETURN_EX(-1)
		return 0;
	}

	template <typename C, typename R>
	static PyObject* freeGet(PyObject* object, R (*function)(C&) )
	{
		typedef typename meta::Select<
			meta::IsConst<C>,
			typename ShadowTraits::TConstCppClassPtr,
			typename ShadowTraits::TCppClassPtr
			>::Type TSelfPtr;
		TSelfPtr self;
		if (ShadowTraits::getObject(object, self) != 0)
		{
			return 0;
		}
		try
		{
			PyObject* result = pyBuildSimpleObject(function(*self));
			return establishMagicalBackLinks(result, object);
		}
		LASS_PYTHON_CATCH_AND_RETURN
	}

	template <typename C, typename P>
	static int freeSet( PyObject* args, PyObject* object, void (*function)(C&, P) )
	{
		typename ShadowTraits::TCppClassPtr self;
		typedef ArgumentTraits<P> TArg; typedef typename TArg::TStorage S; S p = S();
		if(ShadowTraits::getObject(object, self) != 0 || pyGetSimpleObject(args, p) != 0)
		{
			return -1;
		}
		try
		{
			function(*self, TArg::arg(p));
		}
		LASS_PYTHON_CATCH_AND_RETURN_EX(-1)
		return 0;
	}
};



// --- constructors --------------------------------------------------------------------------------

/** allocate a new object with default constructor.
 */
template <typename ShadowTraits>
PyObject* construct( PyTypeObject* subType, PyObject* args )
{
	typedef typename ShadowTraits::TCppClass TCppClass;
	typedef typename ShadowTraits::TCppClassPtr TCppClassPtr;
	typedef typename ShadowTraits::TPyClassPtr TPyClassPtr;
	
	if( decodeTuple(args) != 0 )
	{
		return 0;
	}
	
	try
	{
		TCppClassPtr cppObject(new TCppClass);
		TPyClassPtr result = ShadowTraits::buildObject(std::move(cppObject));
		// actually the iSubType should be used but appearently the tp_dict does not get properly initialized
		// so for now, old-style, consequence: no inheritance from extension classes
		forceObjectType(result, subType);
		return fromSharedPtrToNakedCast(std::move(result));
	}
	LASS_PYTHON_CATCH_AND_RETURN
}
$[
/** allocate a new object with $x arguments.
 */
template <typename ShadowTraits, $(typename P$x)$>
PyObject* construct( PyTypeObject* subType, PyObject* args )
{
	typedef typename ShadowTraits::TCppClass TCppClass;
	typedef typename ShadowTraits::TCppClassPtr TCppClassPtr;
	typedef typename ShadowTraits::TPyClassPtr TPyClassPtr;
	$(typedef ArgumentTraits< P$x > TArg$x; typedef typename TArg$x::TStorage S$x; S$x p$x = S$x();
	)$

	if ( decodeTuple<$(S$x)$>( args, $(p$x)$ ) != 0 )
	{
		return 0;
	}

	try
	{
		TCppClassPtr cppObject;
		{
			DetachThreadState detach;
			cppObject = TCppClassPtr(new TCppClass( $(TArg$x::arg(p$x))$ ));
		}
		TPyClassPtr result = ShadowTraits::buildObject(std::move(cppObject));
		forceObjectType(result, subType);
		return fromSharedPtrToNakedCast(std::move(result));
	}
	LASS_PYTHON_CATCH_AND_RETURN
}
]$



// --- explicit resolver ---------------------------------------------------------------------------

template <typename ShadowTraits, typename R, typename... P>
struct ExplicitResolver
{
	static PyObject* callFunction(PyObject* args, R(*iFunction)(P...))
	{
		return ::lass::python::impl::callFunction<R, P...>(args, iFunction);
	}
	template <typename C> static PyObject* callMethod(PyObject* args, PyObject* object, R(C::* method)(P...))
	{
		return CallMethod<ShadowTraits>::call(args, object, method);
	}
	template <typename C> static PyObject* callMethod(PyObject* args, PyObject* object, R(C::* method)(P...) const)
	{
		return CallMethod<ShadowTraits>::call(args, object, method);
	}
	static PyObject* callFreeMethod(PyObject* args, PyObject* object, R(*freeMethod)(P...))
	{
		return CallMethod<ShadowTraits>::callFree(args, object, freeMethod);
	}
	static PyObject* callConstructor(PyTypeObject* subType, PyObject* args)
	{
		return construct<ShadowTraits, P...>(subType, args);
	}
};

// unwrap TypeTuple
template <typename ShadowTraits, typename R, typename... P>
struct ExplicitResolver<ShadowTraits, R, lass::meta::TypeTuple<P...>>:
	public ExplicitResolver<ShadowTraits, R, P...>
{
};

// unwrap TypeList element per element
// current Head always comes behind already unwrapped elements
template <typename ShadowTraits, typename R, typename Head, typename Tail, typename... P>
struct ExplicitResolver<ShadowTraits, R, lass::meta::TypeList<Head, Tail>, P...> :
	public ExplicitResolver<ShadowTraits, R, Tail, P..., Head>
{
};

// unwrap NullType as an empty TypeList
template <typename ShadowTraits, typename R, typename... P>
struct ExplicitResolver<ShadowTraits, R, lass::meta::NullType, P...>:
	public ExplicitResolver<ShadowTraits, R, P...>
{
};

}

}

}

#if LASS_COMPILER_TYPE == LASS_COMPILER_TYPE_MSVC
#	pragma warning(pop)
#endif

#endif

// EOF
