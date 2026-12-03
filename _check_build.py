import os
import sys

# Change to dashboard directory
os.chdir(r'D:\Nexus-Trading-System-MT5_CLEAN\dashboard')

# Run next build and capture output
result = os.system('.venv\\Scripts\\next build 2>&1')

# Check exit code
if result == 0:
    print('Next.js build completed successfully - no errors')
else:
    print('Next.js build had errors (exit code: {})'.format(result))