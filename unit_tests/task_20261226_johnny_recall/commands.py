import contextlib
import io
import json
from johnny.cli import main


class Commands:
    def cli(self, *args, ok=True):
        out, err = io.StringIO(), io.StringIO()
        argv = ["--state", str(self.store), "--project", str(self.project), *args]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                status = main(argv)
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, 0 if ok else 2, err.getvalue()[:240])
        if ok:
            return json.loads(out.getvalue())
        return err.getvalue()
