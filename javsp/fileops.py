"""Non-overwriting operations for ordinary local filesystem paths."""
import errno
import logging
import os
import shutil

logger = logging.getLogger(__name__)


def path_key(path):
    return os.path.normcase(os.path.abspath(path))


def move_no_replace(src, dst, *, hardlink=False):
    """Create a destination without overwriting it; remove source only after success.

    Regular files only. If the filesystem cannot hard-link, copy using exclusive
    creation. This is not a transactional multi-file move.
    """
    if os.path.islink(src) or not os.path.isfile(src):
        raise OSError(f'Not a regular source file: {src}')
    try:
        os.link(src, dst)
    except OSError as exc:
        fallback = {errno.EXDEV, errno.EPERM, errno.EACCES, errno.ENOSYS,
                    errno.ENOTSUP, errno.EMLINK}
        if hardlink or exc.errno not in fallback:
            raise
        _copy_no_replace(src, dst)
    if not hardlink:
        # If deletion fails, keep both copies rather than risking data loss.
        os.unlink(src)


def _copy_no_replace(src, dst):
    created = False
    try:
        with open(src, 'rb') as source:
            with open(dst, 'xb') as target:
                created = True
                shutil.copyfileobj(source, target, length=1024 * 1024)
                target.flush()
                os.fsync(target.fileno())
        shutil.copystat(src, dst)
    except BaseException:
        if created:
            try:
                os.unlink(dst)
            except OSError:
                logger.exception('Unable to clean incomplete destination: %s', dst)
        raise
