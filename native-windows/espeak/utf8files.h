/* Tiny Voca Fast: eSpeak NG's file functions with UTF-8 paths on Windows, where the C library's take the system's code page:
   the add-on may be in a user's folder with any letters. Included before each source file (-include). */
#ifndef TVF_UTF8FILES
#define TVF_UTF8FILES
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <sys/stat.h>
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define NOGDI
#include <windows.h>

static inline int tvf_wide(const char *path, wchar_t *wide) {
	return MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 1024) != 0;
}
static inline FILE *tvf_fopen(const char *path, const char *mode) {
	wchar_t wide[1024];
	/* binary, as on Linux: the data has the same bytes everywhere */
	return tvf_wide(path, wide) ? _wfopen(wide, mode[0] == 'r' ? L"rb" : mode[0] == 'a' ? L"ab" : L"wb+") : NULL;
}
static inline int tvf_stat(const char *path, struct stat *out) {
	wchar_t wide[1024];
	struct _stat64 found;
	memset(out, 0, sizeof *out);
	if (!tvf_wide(path, wide)) {
		errno = ENOENT;
		return -1;
	}
	if (_wstat64(wide, &found) != 0)
		return -1;
	out->st_mode = found.st_mode;
	out->st_size = found.st_size;
	return 0;
}
static inline void tvf_found(const WIN32_FIND_DATAW *wide, WIN32_FIND_DATAA *out) {
	memset(out, 0, sizeof *out);
	out->dwFileAttributes = wide->dwFileAttributes;
	WideCharToMultiByte(CP_UTF8, 0, wide->cFileName, -1, out->cFileName, sizeof out->cFileName, NULL, NULL);
}
static inline HANDLE tvf_find(const char *path, WIN32_FIND_DATAA *out) {
	wchar_t wide[1024];
	WIN32_FIND_DATAW data;
	HANDLE handle = tvf_wide(path, wide) ? FindFirstFileW(wide, &data) : INVALID_HANDLE_VALUE;
	if (handle != INVALID_HANDLE_VALUE)
		tvf_found(&data, out);
	return handle;
}
static inline BOOL tvf_next(HANDLE handle, WIN32_FIND_DATAA *out) {
	WIN32_FIND_DATAW data;
	if (!FindNextFileW(handle, &data))
		return FALSE;
	tvf_found(&data, out);
	return TRUE;
}
#define fopen(path, mode) tvf_fopen(path, mode)
#define stat(path, out) tvf_stat(path, out)
#undef FindFirstFileA
#undef FindNextFileA
#define FindFirstFileA(path, out) tvf_find(path, out)
#define FindNextFileA(handle, out) tvf_next(handle, out)
#define strerror_r(status, buffer, length) strerror_s(buffer, length, status)
#endif
