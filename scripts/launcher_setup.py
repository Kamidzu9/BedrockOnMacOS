"""Keep Wine setup failures visible in Activity and persistent runtime logs."""
import subprocess

import launcher_diagnostics as diagnostics


def run(command, *, env, stage, timeout, cwd=None, stdout=None):
    # Setup helpers need loader/registry errors even when Play uses quiet debug
    # channels. Inherit stderr so Wine services cannot retain a captured pipe.
    setup_env = dict(env, WINEDEBUG='-all,err+all,warn+seh')
    print(f'Runtime setup: {stage} (timeout: {timeout} seconds)…', flush=True)
    diagnostics.record({'type': 'setup-stage', 'stage': stage,
                        'executable': str(command[0]), 'timeoutSeconds': timeout,
                        'debugChannels': setup_env['WINEDEBUG']}, env)
    try:
        result = subprocess.run(command, env=setup_env, cwd=cwd, stdout=stdout,
                                timeout=timeout, check=True)
    except subprocess.CalledProcessError as error:
        if stdout is not None:
            stdout.flush()
            stdout.seek(0)
            print(stdout.read(), end='', flush=True)
        diagnostics.record_exit(stage, error.returncode, env)
        print(f'Runtime setup failed during {stage} (raw return code {error.returncode}, '
              f'exit status {diagnostics.exit_status(error.returncode)}).', flush=True)
        raise
    except subprocess.TimeoutExpired:
        if stdout is not None:
            stdout.flush()
            stdout.seek(0)
            print(stdout.read(), end='', flush=True)
        diagnostics.record({'type': 'setup-timeout', 'stage': stage,
                            'timeoutSeconds': timeout}, env)
        print(f'Runtime setup timed out during {stage}.', flush=True)
        raise
    except OSError as error:
        print(f'Runtime setup could not start {stage}: {error}', flush=True)
        raise
    diagnostics.record_exit(stage, 0, env)
    return result
