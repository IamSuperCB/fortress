"""How much a request may carry."""

#: The largest image a note may hold.
MAX_IMAGE_BYTES = 10 * 1024 * 1024
#: The largest request body, unless its route allows more. Saying what is wrong with a body
#: costs many times its size in memory.
MAX_BODY_BYTES = 512 * 1024
#: The largest body that is a picture: the picture and room around it.
MAX_IMAGE_BODY_BYTES = MAX_IMAGE_BYTES + 1024 * 1024
#: The largest body that holds a note: 1 MiB of text, which JSON can make six times as long.
MAX_NOTE_BODY_BYTES = 6 * 1024 * 1024 + 64 * 1024
#: The most keys of a request body, or twice its fields if that is more (`api.body`): each
#: unknown one would be a problem of its own.
MAX_BODY_KEYS = 16
#: The most problems a refusal of a request lists.
MAX_ERRORS = 20
