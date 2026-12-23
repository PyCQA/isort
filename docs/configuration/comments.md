# Comments

isort does not sort comments independently. Comments are emitted together with
the import block, and a comment written above one import can end up above a
different import after sorting:

```python
# comment for b
import b
# comment for a
import a
```

becomes:

```python
# comment for b
# comment for a
import a
import b
```

Here the comment for ``b`` ends up above the sorted block rather than next to
``import b``. The exact placement depends on the surrounding imports, so a
comment should not be relied on to stay attached to a particular import.

When an import is split across multiple lines, comments inside the parentheses
are moved to the first line of the resulting statement. For example, with
`multi_line_output = 3`:

```python
from foo import (
    a,
    # comment for b
    b,
    c,
)
```

becomes:

```python
from foo import a, b, c  # comment for b
```

Trailing comments on individual items are moved in the same way. When the items
are joined into one line, their comments move to the end of that line:

```python
from foo import (
    a,  # comment for a
    b,
)
```

becomes:

```python
from foo import a, b  # comment for a
```

isort does not provide options to control the position of individual comments;
the positions above follow from how the import statement is reformatted. If the
exact position of a comment matters, use [`# isort: off` and
`# isort: on`](action_comments.md#isort-off) around the block, or [`# isort:
skip`](action_comments.md#isort-skip) on the import, so that isort leaves those
lines unchanged.
