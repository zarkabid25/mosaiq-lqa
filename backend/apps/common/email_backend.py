"""
Custom email backend to handle SSL certificate issues
"""

import logging
import smtplib
import ssl

from django.core.mail.backends.smtp import EmailBackend as SMTPBackend

logger = logging.getLogger(__name__)


class CustomSMTPEmailBackend(SMTPBackend):
    """Custom SMTP email backend with SSL context handling and TLS fallback"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Create SSL context that doesn't verify certificates
        self.ssl_context = ssl.create_default_context()
        self.ssl_context.check_hostname = False
        self.ssl_context.verify_mode = ssl.CERT_NONE

    def _connection_kwargs(self):
        kwargs = {
            "host": self.host,
            "port": self.port,
            "timeout": self.timeout,
        }
        if hasattr(self, "source_address") and self.source_address:
            kwargs["source_address"] = self.source_address
        return kwargs

    def open(self):
        """Override open method to use custom SSL context with STARTTLS fallback"""
        if self.connection:
            return False

        try:
            if self.use_ssl:
                self.connection = self.ssl_connection_class(
                    context=self.ssl_context, **self._connection_kwargs()
                )
            else:
                self.connection = self.connection_class(**self._connection_kwargs())
                self.connection.ehlo()

                if self.use_tls:
                    try:
                        self.connection.starttls(context=self.ssl_context)
                        self.connection.ehlo()
                    except smtplib.SMTPNotSupportedError:
                        logger.warning(
                            "STARTTLS not supported by %s:%s, proceeding without TLS",
                            self.host,
                            self.port,
                        )

            if self.username:
                self.connection.login(self.username, self.password)
            return True

        except Exception as e:
            if not self.fail_silently:
                raise e
            return False
