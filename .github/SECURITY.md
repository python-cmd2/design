# Security Policy

This repository holds the design documents for [cmd2](https://github.com/python-cmd2/cmd2), and one
test harness which those documents rely on. Nothing here is released, installed by users, or run in
production.

## A vulnerability in cmd2

Report it to the cmd2 project, privately, as its
[security policy](https://github.com/python-cmd2/cmd2/security/policy) describes. **Please do not
report it here, or in any public issue, pull request or discussion.** A design document in this
repository may discuss how cmd2 behaves, but the code and the fix are in the cmd2 repository.

## Something in this repository which should not be public

If you find a credential, a personal detail, or anything else in a document or in this repository's
history which looks as if it was published by mistake, please report it privately and do not open a
public issue:

1. Go to the [Security tab](https://github.com/python-cmd2/design/security) of this repository.
2. Click **Report a vulnerability**.

## A weakness in the test harness or in this repository's workflows

The harness under `plans/toolbar-flicker-harness/` is a development tool which starts processes and
drives terminals on the machine of whoever runs it. It is meant to be run by a developer on their
own machine against their own checkout of cmd2, and it is not hardened for anything else. A flaw in
it, or in the GitHub Actions workflows here, which could harm somebody who runs it or could be used
against this repository, can be reported the same way.
