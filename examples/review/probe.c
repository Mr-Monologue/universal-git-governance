/* Host-only probe: one busy response, then success. No peripheral access. */
#include <stdio.h>

int submit(unsigned channel, unsigned permille);
static unsigned calls;
static unsigned observed_channel;
static unsigned observed_percent;

int port_try_write(unsigned channel, unsigned percent)
{
    ++calls;
    observed_channel = channel;
    observed_percent = percent;
    return calls == 1u ? -2 : 0;
}

static void observe(unsigned channel, unsigned permille)
{
    calls = 0u;
    int result = submit(channel, permille);
    printf("%u %u %u %d\n", calls, observed_channel, observed_percent, result);
}

int main(void)
{
    observe(5u, 1500u);
    observe(3u, 255u);
    observe(0u, 0u);
    return 0;
}
