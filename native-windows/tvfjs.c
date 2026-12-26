/* Tiny Voca Fast: the text front ends that are published in JavaScript, run by QuickJS (jsfront.py). Apache-2.0.
   Only the language itself is there: a script has no files, no network, no programs and no modules. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include "quickjs.h"

#define API __declspec(dllexport)
#define TIMEOUT 20000
#define MEMORY ((size_t)768 << 20)
#define STACK ((size_t)384 << 10)

typedef struct {
	JSRuntime *runtime;
	JSContext *context;
	ULONGLONG deadline;
	char *answer;
} Host;

static int late(JSContext *context, void *opaque) {
	return GetTickCount64() > ((Host *)opaque)->deadline;
}

/* The answer stays valid until the next call. ok = 0: it is the error's text. */
static const char *answer(Host *host, JSValue value, int *ok) {
	JSContext *context = host->context;
	*ok = !JS_IsException(value);
	if (!*ok) {
		JS_FreeValue(context, value);
		value = JS_GetException(context);
	}
	const char *text = JS_ToCString(context, value);
	free(host->answer);
	host->answer = _strdup(text ? text : "error");
	if (!text) {
		*ok = 0;
		JS_FreeValue(context, JS_GetException(context));
	} else
		JS_FreeCString(context, text);
	JS_FreeValue(context, value);
	return host->answer;
}

static void begin(Host *host) {
	JS_UpdateStackTop(host->runtime); /* each call may come from another thread */
	host->deadline = GetTickCount64() + TIMEOUT;
}

API void tvfjs_close(Host *host) {
	if (!host)
		return;
	if (host->runtime)
		JS_UpdateStackTop(host->runtime);
	if (host->context)
		JS_FreeContext(host->context);
	if (host->runtime)
		JS_FreeRuntime(host->runtime);
	free(host->answer);
	free(host);
}

API Host *tvfjs_open(void) {
	Host *host = calloc(1, sizeof(Host));
	if (!host)
		return NULL;
	if ((host->runtime = JS_NewRuntime())) {
		JS_SetMemoryLimit(host->runtime, MEMORY);
		JS_SetMaxStackSize(host->runtime, STACK);
		JS_SetInterruptHandler(host->runtime, late, host);
		host->context = JS_NewContext(host->runtime);
	}
	if (!host->context) {
		tvfjs_close(host);
		return NULL;
	}
	return host;
}

/* `source` must end with a zero byte that `size` leaves out. */
API const char *tvfjs_load(Host *host, const char *source, size_t size, const char *name, int *ok) {
	begin(host);
	JSValue value = JS_Eval(host->context, source, size, name, JS_EVAL_TYPE_GLOBAL);
	if (!JS_IsException(value)) {
		JS_FreeValue(host->context, value);
		value = JS_UNDEFINED;
	}
	return answer(host, value, ok);
}

API const char *tvfjs_read(Host *host, const char *language, const char *text, size_t size, int *ok) {
	begin(host);
	JSContext *context = host->context;
	JSValue global = JS_GetGlobalObject(context);
	JSValue function = JS_GetPropertyStr(context, global, "tvfRead");
	JSValue values[2] = {JS_NewString(context, language), JS_NewStringLen(context, text, size)};
	JSValue result = JS_Call(context, function, global, 2, values);
	JS_FreeValue(context, values[0]);
	JS_FreeValue(context, values[1]);
	JS_FreeValue(context, function);
	JS_FreeValue(context, global);
	return answer(host, result, ok);
}
