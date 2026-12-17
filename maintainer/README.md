# Maintainer tools (not part of the public copy)

`export_public.py` builds the public repository from this private one: committed files only, minus this
folder and the internal review packet, scanned for credentials, personal emails and a private denylist,
committed once by a GitHub no-reply author. It never pushes. See the docstring for usage.

**Approving a version for the Windows host.** The PC's runner updates only to the commit on the `stable`
branch. Move it only after CI passes on that exact commit and the reviewer has approved it:

```
git push origin <commit>:refs/heads/stable
```

Never move `stable` to a commit that is not a descendant of the current one; the PC would refuse it
(different histories) and keep running what it has.
