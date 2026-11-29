"""Pattern of the stage start lines that open a Jenkins console section.

A start line is ``<stage label>: <what it does>`` at OUTPUT. Outcome and end
lines must not match, so no ``: `` may directly follow a label in them.
"""

import re

SECTION_PATTERN = re.compile(
    r"(^| - OUTPUT - )(Implement( step \d+/\d+)?|(Plan|Code) review( \d+)? round \d+"
    r"|Plan creation( step \d+/\d+)?|PR creation( step \d+/\d+)?): "
)
