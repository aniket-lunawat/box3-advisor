"""Box 3 Advisor."""

# Use the operating system's certificate store, so HTTPS still verifies on
# machines where antivirus or a corporate proxy re-signs traffic. This has to
# happen before any HTTP library is imported. Verification stays on throughout.
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass
