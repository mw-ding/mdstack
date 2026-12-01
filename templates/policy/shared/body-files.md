Body files (#2166): write one with the file-write tool, post it in one simple
command and, where told to delete it, `rm` that literal path in a separate
simple command; never chain a heredoc, the post and `rm` in one command.
