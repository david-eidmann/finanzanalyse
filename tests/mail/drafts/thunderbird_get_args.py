"""A Python copy of GetArgs from Thunderbird's MsgComposeCommands.js (read in the installed Thunderbird 161), the
function that splits the argument of 'thunderbird.exe -compose' into fields. Tests use it to show that what
ComposeArgument builds comes back unchanged; it is a test aid, not program code."""


class ThunderbirdGetArgs:
    SEPARATOR = "\x01"

    @classmethod
    def parse(cls, original: str) -> dict[str, str] | None:
        if original == "":
            return None
        data = []
        quote = ""
        prev = ""
        for i, char in enumerate(original):
            following = original[i + 1] if i < len(original) - 1 else ""
            if char == quote and following in (",", ""):
                quote = ""
                data.append(char)
            elif char in ("'", '"') and prev == "=":
                if quote == "":
                    quote = char
                data.append(char)
            elif char == ",":
                data.append(cls.SEPARATOR if quote == "" else char)
            else:
                data.append(char)
            prev = char
        args: dict[str, str] = {}
        for pair in reversed("".join(data).split(cls.SEPARATOR)):
            pos = pair.find("=")
            if pos == -1:
                continue
            name, value = pair[:pos], pair[pos + 1:]
            if value.startswith("'") and value.endswith("'"):
                args[name] = value[1:-1]
            else:
                raise AssertionError(f"field {name} is not in single quotes: {value!r} (the copy decodes no URIs)")
        return args
