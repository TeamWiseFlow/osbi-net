# Repository Instructions

## Communication and Language

- Write all code comments and docstrings in English.
- Write all repository documentation in English, including this file.
- Simplified Chinese documentation is provided in the root `README.zh-CN.md` and the client deployment/user manual `client/README.zh-CN.md`. Other repository documentation is English.
- Keep each Chinese README aligned with its English counterpart when updating their content.

## Model Prompts and Private Configuration

- Built-in model instructions must be generic English. Do not ship production editorial prompts, customer identities, territories or channel statements as defaults.
- Support deployment-specific prompts through external local configuration and task/board overrides. Custom prompts may use any language; preserve the original language of source material and schema identifiers.

## Git Workflow

- The canonical remote is `git@github.com:TeamWiseFlow/osbi-net.git`.
- Do all ongoing development on `dev`.
- Merge changes from `dev` into `master` through pull requests.
- Do not push directly to `master` after the initial branch publication.
