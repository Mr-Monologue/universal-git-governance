/* Submit one sample without waiting. Input is in permille. */
int port_try_write(unsigned channel, unsigned percent);
int submit(unsigned channel, unsigned permille)
{
    (void)channel;
    (void)permille;
    return -1;
}
