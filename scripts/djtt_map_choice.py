"""Original venue-click selection: first matching candidate, no RNG draw."""
from djtt_story_rewards import read,write


def select_venue(state,venue):
    if len(state)!=4096 or type(venue)is not int or not 0<=venue<29:raise ValueError('venue choice requires a full source page and valid venue')
    if state[0x1e8]==1:return state
    result=bytearray(state)
    for candidate in range(15):
        for entry in range(7):
            if read(state,0x40+candidate*28+entry*4)==venue:
                write(result,0,read(state,4+candidate*4));write(result,0x1e4,venue);result[0x1e8]=1
                return bytes(result)
    return bytes(result)
