/* verify-fable test stub of <xenstore.h> */
#include <stdbool.h>
#include <stdint.h>
struct xs_handle;
typedef uint32_t xs_transaction_t;
#define XBT_NULL 0
struct xs_handle *xs_domain_open(void);
bool xs_write(struct xs_handle *h, xs_transaction_t t, const char *path, const void *data, unsigned int len);
