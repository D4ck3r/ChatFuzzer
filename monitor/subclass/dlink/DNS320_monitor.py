from monitor.interface.monitor_interface import MonitorInterface
import logging
import re

class DNS320Monitor(MonitorInterface):
    def __init__(self) -> None:
        pass

    def check_login(self, response):
        is_redirect  = False
        # logging.info("DNS320 check_login"+str(response))

        if response == "":
            logging.info("check login 302 ")
            is_redirect = True
        else:
            is_redirect = b"404 Not Found" in response
        return is_redirect

    def restruct_session(self, session, package):
        return re.sub(rb"Cookie: .*\r\n", b"Cookie: " + session + b"\r\n", package)

    def extract_session(self, response):
        session = "username=admin"
        return session.encode("utf-8")
