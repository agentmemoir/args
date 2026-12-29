Bash 4.4 and later printed "ignored null byte in input" when a driver read of a run file held a NUL byte. Those reads now drop NUL bytes first, as the idle window already did.
