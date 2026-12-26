/* Windows is little-endian, as eSpeak NG's data is. */
#ifndef TVF_ENDIAN
#define TVF_ENDIAN
#include <sys/param.h>
#ifndef BYTE_ORDER
#define LITTLE_ENDIAN 1234
#define BIG_ENDIAN 4321
#define BYTE_ORDER LITTLE_ENDIAN
#endif
#define le16toh(x) (x)
#define le32toh(x) (x)
#define htole16(x) (x)
#define htole32(x) (x)
#endif
