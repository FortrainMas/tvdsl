#ifndef DEDUPLICATE
#define DEDUPLICATE 0
#endif
#define MAX_ATTEMPTS 2
#define REQUEST_ID 1

mtype = { REQUEST, ACK, CLOSE };
chan requests = [1] of { mtype, byte };
chan replies = [1] of { mtype, byte };

byte attempts = 0;
byte executions = 0;
byte lost_acks = 0;
bool started = false;
bool acknowledged = false;
bool timed_out = false;

active proctype Client() {
    started = true;
    do
    :: !acknowledged && attempts < MAX_ATTEMPTS ->
        attempts++;
        requests!REQUEST, REQUEST_ID;
        if
        :: replies?ACK, REQUEST_ID -> acknowledged = true
        :: timeout -> skip
        fi
    :: else -> break
    od;

    if
    :: acknowledged -> skip
    :: else -> timed_out = true
    fi;
    requests!CLOSE, REQUEST_ID;
}

active proctype Server() {
    byte id;
#if DEDUPLICATE
    byte last_processed = 0;
#endif
    do
    :: requests?REQUEST, id ->
#if DEDUPLICATE
        if
        :: id == last_processed -> skip
        :: else -> executions++; last_processed = id
        fi;
#else
        executions++;
#endif
        if
        :: replies!ACK, id
        :: lost_acks++
        fi
    :: requests?CLOSE, id -> break
    od
}

ltl at_most_once { [] (executions <= 1) }
ltl ack_after_apply { [] (acknowledged -> (executions > 0)) }
ltl one_outcome { [] !(acknowledged && timed_out) }
ltl eventual_outcome { [] (started -> <> (acknowledged || timed_out)) }
