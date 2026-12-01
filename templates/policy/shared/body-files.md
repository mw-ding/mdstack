Body files (#2166): write a `--body-file` file with the harness's file-write
tool, not a heredoc; post it in one simple command. Where told to delete it,
run `rm` on that one literal path in a separate simple command. Never chain a
heredoc, the post and `rm` in one command: a safety dialog stalls it.
