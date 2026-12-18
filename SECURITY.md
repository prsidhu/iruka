# Security

Iruka reads local files and writes local files. It makes no network calls and has no dependencies.
The example scripts under `examples/bc5cdr` are the exception: `build.py` downloads a public corpus
and `run_model.py` calls a model API you point it at.

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's private reporting instead:
the **Security** tab of this repository, then **Report a vulnerability**.

Worth reporting: a scorecard or stdout that leaks document text, ids or names (they are meant to hold
none), or an input file that makes Iruka write outside the paths it was given.

## Your data

Detail files (`--detail-out`) and review sheets hold your documents' text. The default `.gitignore`
keeps them out of a commit; keep it that way in your own repository.
