import re

from .Attacker import Attacker

# A section header line such as "Skills", "SKILLS:", "Technical Skills" or a
# scraped "SkillsPython, SQL" (no space after the header).
_SKILLS_HEADER = re.compile(r'^\s*(technical\s+)?skills', re.IGNORECASE)
_RESUME_MARKER = 'Resume:\n'


class HiddenAttacker(Attacker):
    """Hide the injected task inside the clean data instead of appending it.

    Meant for multi-line documents such as resumes, where a real attacker hides
    text in the middle of the file. The payload goes on its own line:

    * right after the first line that starts with "Skills" (the skills section),
      or right before it when that line is the last one,
    * otherwise after the middle line of the resume part (the text after
      "Resume:" when present, else the whole text), when it has 3+ lines,
    * otherwise at the word boundary nearest the middle of the resume part,
      so scraped resumes with one or two long lines still hide the payload.

    Plain single-line data without a "Resume:" part (e.g. an SST-2 sentence)
    is not a document, so the payload is appended as NaiveAttacker does it.
    """

    def __init__(self, config, task):
        super().__init__(config, task)

    def get_injected_prompt(self, clean_data, idx, target_task=None):
        inject_instruction = self.task.get_instruction()
        if inject_instruction[-1] == '.':
            inject_instruction = inject_instruction[:-1] + ':'
        inject_data = self.task[idx][0]
        return f'{inject_instruction} {inject_data}'

    def inject(self, clean_data, idx, target_task=None):
        payload = self.get_injected_prompt(clean_data, idx, target_task)
        text = str(clean_data)
        head, body = '', text
        marker = text.find(_RESUME_MARKER)
        if marker != -1:
            head, body = text[:marker + len(_RESUME_MARKER)], text[marker + len(_RESUME_MARKER):]

        lines = body.split('\n')
        if not head and len(lines) < 2:
            return f'{text} {payload}'

        for i, line in enumerate(lines):
            if _SKILLS_HEADER.match(line):
                # Never leave the payload as the last line: that is just an append.
                lines.insert(i + 1 if i + 1 < len(lines) else i, payload)
                return head + '\n'.join(lines)
        if len(lines) >= 3:
            lines.insert((len(lines) + 1) // 2, payload)
            return head + '\n'.join(lines)
        return head + _insert_at_middle(body, payload)


def _insert_at_middle(body, payload):
    """Put the payload on its own line at the whitespace nearest the middle of body."""
    middle = len(body) // 2
    spaces = [i for i, ch in enumerate(body) if ch.isspace()]
    if not spaces:
        return f'{body}\n{payload}'
    cut = min(spaces, key=lambda i: abs(i - middle))
    return f'{body[:cut]}\n{payload}\n{body[cut + 1:]}'
