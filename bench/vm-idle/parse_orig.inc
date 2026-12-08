long prev_used_mem;
long prev_used_swap;
int used_mem_change_threshold;
int used_swap_change_threshold;
int delay;
int usr1_received;

typedef struct {
    char *mem;
    char *swap;
} UsedMem;

UsedMem *parse(const char *meminfo_buf, const char* dom_current_buf)
{
	const char *ptr = meminfo_buf;
	static char used_mem_buf[4096];
	static char used_swap_buf[4096];
	long long val;
	int len;
	int ret;
	long long MemTotal = 0, MemFree = 0, Buffers = 0, Cached = 0, SwapTotal =
	    0, SwapFree = 0;
	unsigned long long key;
	long long used_mem, used_mem_diff;
	long long used_swap, used_swap_diff;
	char *ret_mem = NULL, *ret_swap = NULL;
	int nitems = 0;
	UsedMem *data = malloc(sizeof(*data));

	while (nitems != (1<<6)-1 || !*ptr) {
		ret = sscanf(ptr, "%*s %lld kB\n%n", &val, &len);
		if (ret < 1 || len < (int)sizeof (unsigned long long)) {
			ptr += len;
			continue;
		}
		key = *(unsigned long long *) ptr;
		if (key == *(unsigned long long *) "MemTotal:") {
			MemTotal = val;
			nitems |= 1;
		} else if (key == *(unsigned long long *) "MemFree:") {
			MemFree = val;
			nitems |= 2;
		} else if (key == *(unsigned long long *) "Buffers:") {
			Buffers = val;
			nitems |= 4;
		} else if (key == *(unsigned long long *) "Cached:  ") {
			Cached = val;
			nitems |= 8;
		} else if (key == *(unsigned long long *) "SwapTotal:") {
			SwapTotal = val;
			nitems |= 16;
		} else if (key == *(unsigned long long *) "SwapFree:") {
			SwapFree = val;
			nitems |= 32;
		}

		ptr += len;
	}

	if(dom_current_buf) {
		long long DomTotal = strtoll(dom_current_buf, 0, 10);
		if(DomTotal)
			MemTotal = DomTotal;
	}

	used_mem = MemTotal - Buffers - Cached - MemFree + SwapTotal - SwapFree;
	used_swap = SwapTotal - SwapFree;

	if (used_mem >= 0) {
		used_mem_diff = used_mem - prev_used_mem;
		if (used_mem_diff < 0)
			used_mem_diff = -used_mem_diff;
		if (used_mem_diff > used_mem_change_threshold
			|| prev_used_mem == 0
		|| (used_mem > prev_used_mem && used_mem / 10 > (MemTotal+12) / 13
			&& used_mem_diff > used_mem_change_threshold/2)) {
			prev_used_mem = used_mem;
			snprintf(used_mem_buf, sizeof(used_mem_buf), "%lld", used_mem);
			ret_mem = used_mem_buf;
		}
	}

	if (used_swap >= 0) {
		used_swap_diff = used_swap - prev_used_swap;
		if (used_swap_diff < 0)
			used_swap_diff = -used_swap_diff;
		if (used_swap_diff > used_swap_change_threshold || prev_used_swap == 0) {
			prev_used_swap = used_swap;
			snprintf(used_swap_buf, sizeof(used_swap_buf), "%lld", used_swap);
			ret_swap = used_swap_buf;
		}
	}

	data->mem = ret_mem;
	data->swap = ret_swap;
	return data;
}
