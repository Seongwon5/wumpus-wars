/* _wwfast: 웜퍼스 워즈 연산 계량 가속 (선택 모듈). 없으면 ops.py · costs.py 의 파이썬 코드가 똑같이 돈다.
 *
 * - Counter: 계량기 상태 (count · limit · active) 와 sys.monitoring 콜백 (on_line · on_jump).
 *   파이썬 Meter._on_line / _on_jump 와 같은 일을 한다: active 이면 1 더하고, limit 을 넘으면 OpsExceeded.
 * - bin(op, a, b): 두 값이 정확히 int · float · bool · complex 이면 op(a, b) 만 (원래도 비용 0).
 *   아니면 파이썬 원래 함수 (fallback) 를 그대로 부른다 → 비용 · 결과 · 예외가 같다.
 * - contains(a, b): b 가 정확히 set · frozenset · dict 이면 a in b (원래도 비용 0). 아니면 파이썬 원래 함수.
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>

typedef struct {
    PyObject_HEAD
    long long count;
    long long limit;
    int active;
    PyObject *exc;          /* OpsExceeded 클래스 */
    PyObject *disable;      /* sys.monitoring.DISABLE */
} Counter;

static int counter_tick(Counter *self, long long n) {
    self->count += n;
    if (self->count > self->limit) {
        PyErr_SetNone(self->exc);
        return -1;
    }
    return 0;
}

static PyObject *counter_on_line(Counter *self, PyObject *const *args, Py_ssize_t nargs) {
    if (self->active && counter_tick(self, 1) < 0)
        return NULL;
    Py_RETURN_NONE;
}

static PyObject *counter_on_jump(Counter *self, PyObject *const *args, Py_ssize_t nargs) {
    if (nargs != 3) {
        PyErr_SetString(PyExc_TypeError, "on_jump(code, src, dst)");
        return NULL;
    }
    /* dst < src: 뒤로 뛴 것만 센다 (파이썬과 같은 비교: 작은 정수) */
    long long src = PyLong_AsLongLong(args[1]);
    if (src == -1 && PyErr_Occurred()) return NULL;
    long long dst = PyLong_AsLongLong(args[2]);
    if (dst == -1 && PyErr_Occurred()) return NULL;
    if (dst >= src)                 /* 앞으로 뛰는 자리: 늘 앞으로 뛴다 → 이 자리의 이 사건을 끈다 (셈은 같다) */
        return Py_NewRef(self->disable);
    if (self->active && counter_tick(self, 1) < 0)
        return NULL;
    Py_RETURN_NONE;
}

/* charge(n): costs._charge 와 같다 — active 이고 n > 0 이면 n 을 더하고 한도를 넘으면 OpsExceeded */
static PyObject *counter_charge(Counter *self, PyObject *const *args, Py_ssize_t nargs) {
    if (nargs != 1) { PyErr_SetString(PyExc_TypeError, "charge(n)"); return NULL; }
    if (!self->active) Py_RETURN_NONE;
    long long n = PyLong_AsLongLong(args[0]);
    if (n == -1 && PyErr_Occurred()) return NULL;
    if (n > 0 && counter_tick(self, n) < 0) return NULL;
    Py_RETURN_NONE;
}

static PyMethodDef counter_methods[] = {
    {"charge", (PyCFunction)(void (*)(void))counter_charge, METH_FASTCALL, NULL},
    {"on_line", (PyCFunction)(void (*)(void))counter_on_line, METH_FASTCALL, NULL},
    {"on_jump", (PyCFunction)(void (*)(void))counter_on_jump, METH_FASTCALL, NULL},
    {NULL, NULL, 0, NULL}
};

static PyObject *counter_get_count(Counter *self, void *c) { return PyLong_FromLongLong(self->count); }
static int counter_set_count(Counter *self, PyObject *v, void *c) {
    long long x = PyLong_AsLongLong(v);
    if (x == -1 && PyErr_Occurred()) return -1;
    self->count = x; return 0;
}
static PyObject *counter_get_limit(Counter *self, void *c) { return PyLong_FromLongLong(self->limit); }
static int counter_set_limit(Counter *self, PyObject *v, void *c) {
    long long x = PyLong_AsLongLong(v);
    if (x == -1 && PyErr_Occurred()) return -1;
    self->limit = x; return 0;
}
static PyObject *counter_get_active(Counter *self, void *c) { return PyBool_FromLong(self->active); }
static int counter_set_active(Counter *self, PyObject *v, void *c) {
    int x = PyObject_IsTrue(v);
    if (x < 0) return -1;
    self->active = x; return 0;
}

static PyGetSetDef counter_getset[] = {
    {"count", (getter)counter_get_count, (setter)counter_set_count, NULL, NULL},
    {"limit", (getter)counter_get_limit, (setter)counter_set_limit, NULL, NULL},
    {"active", (getter)counter_get_active, (setter)counter_set_active, NULL, NULL},
    {NULL}
};

static int counter_init(Counter *self, PyObject *args, PyObject *kw) {
    PyObject *exc, *dis;
    if (!PyArg_ParseTuple(args, "OO", &exc, &dis)) return -1;
    Py_INCREF(exc);
    Py_XSETREF(self->exc, exc);
    Py_INCREF(dis);
    Py_XSETREF(self->disable, dis);
    self->count = 0; self->limit = 0; self->active = 0;
    return 0;
}

static void counter_dealloc(Counter *self) {
    Py_XDECREF(self->exc);
    Py_XDECREF(self->disable);
    Py_TYPE(self)->tp_free((PyObject *)self);
}

static PyTypeObject CounterType = {
    PyVarObject_HEAD_INIT(NULL, 0)
    .tp_name = "wumpus._wwfast.Counter",
    .tp_basicsize = sizeof(Counter),
    .tp_flags = Py_TPFLAGS_DEFAULT,
    .tp_new = PyType_GenericNew,
    .tp_init = (initproc)counter_init,
    .tp_dealloc = (destructor)counter_dealloc,
    .tp_methods = counter_methods,
    .tp_getset = counter_getset,
};

/* ---- 비용 도우미의 빠른 길 ---- */
static PyObject *bin_fallback = NULL;       /* 파이썬 원래 ww_bin */
static PyObject *in_fallback = NULL;        /* 파이썬 원래 ww_in */

static inline int exact_num(PyObject *o) {
    PyTypeObject *t = Py_TYPE(o);
    return t == &PyLong_Type || t == &PyFloat_Type || t == &PyBool_Type || t == &PyComplex_Type;
}

static PyObject *fast_bin(PyObject *mod, PyObject *const *args, Py_ssize_t nargs) {
    if (nargs == 3 && exact_num(args[1]) && exact_num(args[2]))
        return PyObject_Vectorcall(args[0], args + 1, 2, NULL);
    return PyObject_Vectorcall(bin_fallback, args, nargs, NULL);
}

static PyObject *fast_in(PyObject *mod, PyObject *const *args, Py_ssize_t nargs) {
    if (nargs == 2) {
        PyTypeObject *t = Py_TYPE(args[1]);
        if (t == &PySet_Type || t == &PyFrozenSet_Type || t == &PyDict_Type) {
            int r = PySequence_Contains(args[1], args[0]);
            if (r < 0) return NULL;
            return PyBool_FromLong(r);
        }
    }
    return PyObject_Vectorcall(in_fallback, args, nargs, NULL);
}

static PyObject *set_fallbacks(PyObject *mod, PyObject *args) {
    PyObject *b, *i;
    if (!PyArg_ParseTuple(args, "OO", &b, &i)) return NULL;
    Py_INCREF(b); Py_XSETREF(bin_fallback, b);
    Py_INCREF(i); Py_XSETREF(in_fallback, i);
    Py_RETURN_NONE;
}

/* mem_ok(mem, size): 길이가 size 이고 모든 칸이 정확히 int 이며 32비트 부호 있는 범위면 True (엔진이 고칠 것이 없다) */
static PyObject *mem_ok(PyObject *mod, PyObject *const *args, Py_ssize_t nargs) {
    if (nargs != 2 || !PyList_CheckExact(args[0])) Py_RETURN_FALSE;
    Py_ssize_t size = PyLong_AsSsize_t(args[1]);
    if (size == -1 && PyErr_Occurred()) return NULL;
    PyObject *lst = args[0];
    if (PyList_GET_SIZE(lst) != size) Py_RETURN_FALSE;
    for (Py_ssize_t i = 0; i < size; i++) {
        PyObject *v = PyList_GET_ITEM(lst, i);
        if (Py_TYPE(v) != &PyLong_Type) Py_RETURN_FALSE;
        int over = 0;
        long long x = PyLong_AsLongLongAndOverflow(v, &over);
        if (over || x < -2147483648LL || x > 2147483647LL) Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}


/* ---- 비용 도우미 (ww_call · ww_meth · ww_bin 느린 길) 의 흔한 경우 ----
 * 원칙: 정확한 내장 종류만 C 에서 처리하고, 조금이라도 다르면 (상속 · 키워드 인자 · sorted 등) 파이썬 원래 함수로 넘긴다.
 * 넘기기 전에는 아무 비용도 더하지 않는다 (파이썬이 처음부터 다시 하므로 두 번 세지 않는다).
 */
static Counter *g_counter = NULL;
static PyObject *g_feed_first = NULL;   /* tuple: sum min max any all list tuple set frozenset dict heapify */
static PyObject *g_min = NULL, *g_max = NULL;
static PyObject *g_deque = NULL, *g_dkeys = NULL, *g_dvals = NULL, *g_ditems = NULL;
static PyObject *g_self_n = NULL, *g_args_n = NULL, *g_both_n = NULL, *g_heap_log = NULL;
static PyObject *g_s_sort = NULL, *g_s_mc = NULL, *g_s_heapify = NULL;
static PyObject *g_mul = NULL, *g_imul = NULL;
static PyObject *call_fallback = NULL, *meth_fallback = NULL;

/* 정확한 '길이 있는' 종류면 길이 (0 이상), 아니면 -1. 길이 계산 오류면 -2 (파이썬에 넘겨 같은 오류를 내게) */
static Py_ssize_t sized_exact(PyObject *x) {
    PyTypeObject *t = Py_TYPE(x);
    if (t == &PyList_Type || t == &PyTuple_Type || t == &PySet_Type || t == &PyFrozenSet_Type || t == &PyDict_Type ||
        t == &PyUnicode_Type || t == &PyBytes_Type || t == &PyByteArray_Type || t == &PyRange_Type ||
        (PyObject *)t == g_deque || (PyObject *)t == g_dkeys || (PyObject *)t == g_dvals || (PyObject *)t == g_ditems) {
        Py_ssize_t n = PyObject_Size(x);
        if (n < 0) { PyErr_Clear(); return -2; }
        return n;
    }
    return -1;
}

/* _n(x) 의 정확한 종류판: 길이 있는 종류면 길이, 정확한 숫자 · None 이면 0, 그 밖은 -1 (모름 → 파이썬으로) */
static Py_ssize_t n_exact(PyObject *x) {
    Py_ssize_t n = sized_exact(x);
    if (n >= 0) return n;
    if (n == -2) return -1;
    if (exact_num(x) || x == Py_None) return 0;
    return -1;
}

/* _feed(x) 가 비용만 더하고 x 를 그대로 넘기는 경우: 길이 있는 종류 (비용 = 길이), 제너레이터 · 정확한 숫자 · None (비용 0).
 * 그 밖 (map · zip · 상속한 종류 ...) 은 -1 */
static Py_ssize_t feed_exact(PyObject *x) {
    Py_ssize_t n = sized_exact(x);
    if (n >= 0) return n;
    if (n == -2) return -1;
    if (PyGen_CheckExact(x) || exact_num(x) || x == Py_None) return 0;
    return -1;
}

static int charge(long long n) {
    if (g_counter && g_counter->active && n > 0) return counter_tick(g_counter, n);
    return 0;
}

static long long bitlen(long long n) { long long b = 0; while (n > 0) { b++; n >>= 1; } return b; }   /* = ceil(log2(n + 1)) */
static long long nlogn(long long n) { long long c = bitlen(n); return n * (c > 1 ? c : 1); }

static PyObject *fast_call(PyObject *mod, PyObject *const *args, size_t nargsf, PyObject *kwnames) {
    Py_ssize_t nargs = PyVectorcall_NARGS(nargsf);
    if (nargs < 1 || (kwnames && PyTuple_GET_SIZE(kwnames) > 0) || !g_counter)
        return PyObject_Vectorcall(call_fallback, args, nargsf, kwnames);
    PyObject *fn = args[0];
    Py_ssize_t n = nargs - 1;
    int feed_first = 0;
    for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(g_feed_first); i++)
        if (PyTuple_GET_ITEM(g_feed_first, i) == fn) { feed_first = 1; break; }
    if (feed_first) {
        if (n == 0) return PyObject_Vectorcall(fn, args + 1, 0, NULL);
        if ((fn == g_min || fn == g_max) && n > 1) {
            if (charge(n) < 0) return NULL;
            return PyObject_Vectorcall(fn, args + 1, n, NULL);
        }
        Py_ssize_t c = feed_exact(args[1]);
        if (c < 0) return PyObject_Vectorcall(call_fallback, args, nargsf, kwnames);
        if (charge(c) < 0) return NULL;
        return PyObject_Vectorcall(fn, args + 1, n, NULL);
    }
    return PyObject_Vectorcall(call_fallback, args, nargsf, kwnames);   /* sorted · nlargest · 이름을 다시 만든 함수 등 */
}

static PyObject *fast_meth(PyObject *mod, PyObject *const *args, size_t nargsf, PyObject *kwnames) {
    Py_ssize_t nargs = PyVectorcall_NARGS(nargsf);
    if (nargs < 2 || (kwnames && PyTuple_GET_SIZE(kwnames) > 0) || !g_counter || !PyUnicode_CheckExact(args[1]))
        return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
    PyObject *obj = args[0], *name = args[1];
    PyObject *const *rest = args + 2;
    Py_ssize_t n = nargs - 2;
    PyTypeObject *t = Py_TYPE(obj);
    int recv = (t == &PyList_Type || t == &PyTuple_Type || t == &PySet_Type || t == &PyFrozenSet_Type || t == &PyDict_Type ||
                t == &PyUnicode_Type || t == &PyBytes_Type || t == &PyByteArray_Type || (PyObject *)t == g_deque);
    int is_mod = PyModule_CheckExact(obj);
    if (!recv && !is_mod)
        return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
    long long cost = 0;                 /* 먼저 더할 비용 (파이썬 ww_meth 와 같은 순서) */
    long long arg_cost[16];             /* 그다음 인자마다 차례로 더할 비용 (파이썬의 _feed 가 하나씩 더하는 것과 같게) */
    Py_ssize_t n_arg_cost = 0;
    if (n > 16) return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
    if (is_mod) {
        int is_heapify = PyUnicode_Compare(name, g_s_heapify) == 0;
        int is_log = PySet_Contains(g_heap_log, name) == 1;
        if (is_heapify && n > 0) {
            Py_ssize_t c = n_exact(rest[0]);
            if (c < 0) return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
            cost = c;
        } else if (is_log && n > 0) {
            Py_ssize_t c = n_exact(rest[0]);
            if (c < 0) return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
            cost = 1 + bitlen(c);
        } else if (!is_heapify && !is_log) {
            return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);   /* nlargest · nsmallest 등 */
        }
    } else {
        Py_ssize_t self_n = sized_exact(obj);
        if (self_n < 0) return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
        if (PyUnicode_Compare(name, g_s_sort) == 0 || PyUnicode_Compare(name, g_s_mc) == 0) {
            cost = nlogn(self_n);
        } else if (PySet_Contains(g_self_n, name) == 1) {
            cost = self_n;
        } else {
            int both = PySet_Contains(g_both_n, name) == 1;
            if (both || PySet_Contains(g_args_n, name) == 1) {
                if (both) cost = self_n;
                for (Py_ssize_t i = 0; i < n; i++) {
                    Py_ssize_t c = feed_exact(rest[i]);
                    if (c < 0) return PyObject_Vectorcall(meth_fallback, args, nargsf, kwnames);
                    arg_cost[n_arg_cost++] = c;
                }
            }
        }
    }
    PyObject *f = PyObject_GetAttr(obj, name);          /* 파이썬과 같이: 메서드를 먼저 찾는다 (없으면 그 오류, 비용 없음) */
    if (!f) return NULL;
    if (charge(cost) < 0) { Py_DECREF(f); return NULL; }
    for (Py_ssize_t i = 0; i < n_arg_cost; i++)      /* 한도를 넘는 순간 멈추는 자리까지 파이썬과 같게: 하나씩 더한다 */
        if (charge(arg_cost[i]) < 0) { Py_DECREF(f); return NULL; }
    PyObject *r = PyObject_Vectorcall(f, rest, n, NULL);
    Py_DECREF(f);
    return r;
}

/* ww_bin: 숫자끼리는 바로. 곱하기가 아니고 두 값이 모두 '정확히 아는' 종류면 비용 = 두 길이의 합 (숫자 · None 은 0) */
static PyObject *fast_bin2(PyObject *mod, PyObject *const *args, Py_ssize_t nargs) {
    if (nargs == 3 && exact_num(args[1]) && exact_num(args[2]))
        return PyObject_Vectorcall(args[0], args + 1, 2, NULL);
    if (nargs == 3 && g_counter && args[0] != g_mul && args[0] != g_imul) {
        Py_ssize_t a = n_exact(args[1]), b = n_exact(args[2]);
        if (a >= 0 && b >= 0) {
            if (charge((long long)a + b) < 0) return NULL;
            return PyObject_Vectorcall(args[0], args + 1, 2, NULL);
        }
    }
    return PyObject_Vectorcall(bin_fallback, args, nargs, NULL);
}

static PyObject *configure(PyObject *mod, PyObject *args) {
    PyObject *counter, *ff, *mn, *mx, *dq, *dk, *dv, *di, *sn, *an, *bn, *hl, *mul, *imul, *cfb, *mfb;
    if (!PyArg_ParseTuple(args, "OOOOOOOOOOOOOOOO", &counter, &ff, &mn, &mx, &dq, &dk, &dv, &di, &sn, &an, &bn, &hl, &mul, &imul, &cfb, &mfb))
        return NULL;
    if (!PyObject_TypeCheck(counter, &CounterType) || !PyTuple_Check(ff)) { PyErr_SetString(PyExc_TypeError, "configure"); return NULL; }
#define KEEP(dst, src) do { Py_INCREF(src); Py_XSETREF(dst, src); } while (0)
    Py_INCREF(counter); Py_XSETREF(g_counter, (Counter *)counter);
    KEEP(g_feed_first, ff); KEEP(g_min, mn); KEEP(g_max, mx);
    KEEP(g_deque, dq); KEEP(g_dkeys, dk); KEEP(g_dvals, dv); KEEP(g_ditems, di);
    KEEP(g_self_n, sn); KEEP(g_args_n, an); KEEP(g_both_n, bn); KEEP(g_heap_log, hl);
    KEEP(g_mul, mul); KEEP(g_imul, imul); KEEP(call_fallback, cfb); KEEP(meth_fallback, mfb);
#undef KEEP
    if (!g_s_sort) {
        g_s_sort = PyUnicode_InternFromString("sort");
        g_s_mc = PyUnicode_InternFromString("most_common");
        g_s_heapify = PyUnicode_InternFromString("heapify");
    }
    Py_RETURN_NONE;
}

static PyMethodDef mod_methods[] = {
    {"call", (PyCFunction)(void (*)(void))fast_call, METH_FASTCALL | METH_KEYWORDS, NULL},
    {"meth", (PyCFunction)(void (*)(void))fast_meth, METH_FASTCALL | METH_KEYWORDS, NULL},
    {"bin2", (PyCFunction)(void (*)(void))fast_bin2, METH_FASTCALL, NULL},
    {"configure", configure, METH_VARARGS, NULL},
    {"mem_ok", (PyCFunction)(void (*)(void))mem_ok, METH_FASTCALL, NULL},
    {"bin", (PyCFunction)(void (*)(void))fast_bin, METH_FASTCALL, NULL},
    {"contains", (PyCFunction)(void (*)(void))fast_in, METH_FASTCALL, NULL},
    {"set_fallbacks", set_fallbacks, METH_VARARGS, NULL},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef moddef = {PyModuleDef_HEAD_INIT, "_wwfast", NULL, -1, mod_methods};

PyMODINIT_FUNC PyInit__wwfast(void) {
    if (PyType_Ready(&CounterType) < 0) return NULL;
    PyObject *m = PyModule_Create(&moddef);
    if (!m) return NULL;
    Py_INCREF(&CounterType);
    if (PyModule_AddObject(m, "Counter", (PyObject *)&CounterType) < 0) { Py_DECREF(&CounterType); Py_DECREF(m); return NULL; }
    return m;
}
