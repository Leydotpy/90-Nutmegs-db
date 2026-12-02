from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from smtplib import SMTPException

from django.core.mail.backends.smtp import EmailBackend


class AccountSMTPBackend(EmailBackend):
    """Use the standard SMTPUTF8 envelope for international mailbox local parts."""

    def _send(self, email_message):
        recipients = email_message.recipients()
        if not recipients or all(
            value.isascii() for value in [email_message.from_email, *recipients]
        ):
            return super()._send(email_message)  # type: ignore[misc]  # Django hook omitted by stubs

        # Django 5.2 otherwise encodes a Unicode local part as an RFC 2047 display word.
        # Keep its MIME body, attachments, header validation and configured TLS transport.
        message = BytesParser(policy=policy.SMTPUTF8).parsebytes(email_message.message().as_bytes())
        sender = email_message.from_email
        for name, addresses in (
            ("From", [sender]),
            ("To", email_message.to),
            ("Cc", email_message.cc),
            ("Reply-To", email_message.reply_to),
        ):
            if addresses and name in message:
                message.replace_header(name, ", ".join(addresses))
        envelope = [address for _, address in getaddresses(recipients)]
        if self.connection is None:
            raise SMTPException("SMTP connection unavailable")
        try:
            # smtplib negotiates SMTPUTF8 and rejects a relay without that extension.
            self.connection.send_message(message, getaddresses([sender])[0][1], envelope)
        except SMTPException:
            if not self.fail_silently:
                raise
            return False
        return True
