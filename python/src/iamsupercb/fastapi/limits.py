"""How much a request may carry."""

#: The largest image a note may hold.
MAX_IMAGE_BYTES = 10 * 1024 * 1024
#: The largest request body: an image and room around it.
MAX_BODY_BYTES = MAX_IMAGE_BYTES + 1024 * 1024
