import smtplib
import traceback
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
from .config import Config

def send_email_notification(subject: str, body: str, 
                          sender_email: str = None, 
                          sender_password: str = None,
                          receiver_email: str = None,
                          smtp_server: str = None,
                          smtp_port: int = None):
    """发送邮件通知"""
    # 使用配置中的默认值
    sender_email = sender_email or Config.SENDER_EMAIL
    sender_password = sender_password or Config.SENDER_AUTH_CODE
    receiver_email = receiver_email or Config.RECEIVER_EMAIL
    smtp_server = smtp_server or Config.SMTP_SERVER
    smtp_port = smtp_port or Config.SMTP_PORT
    
    if not all([sender_email, sender_password, receiver_email]):
        print("邮件配置不完整，跳过发送邮件")
        return
    
    sender_display_name = "Python Script Notifier"
    
    msg = MIMEText(body, 'plain', 'utf-8')
    msg['From'] = formataddr((sender_display_name, sender_email))
    msg['To'] = Header(receiver_email, 'utf-8')
    msg['Subject'] = Header(subject, 'utf-8')
    
    try:
        if smtp_port == 465:
            smtp_obj = smtplib.SMTP_SSL(smtp_server, smtp_port)
        else:
            smtp_obj = smtplib.SMTP(smtp_server, smtp_port)
            smtp_obj.starttls()
        
        smtp_obj.login(sender_email, sender_password)
        smtp_obj.sendmail(sender_email, [receiver_email], msg.as_string())
        print("邮件发送成功")
    except smtplib.SMTPException as e:
        print(f"Error: 无法发送邮件 - {e}")
        print(traceback.format_exc())
    except Exception as e:
        print(f"一个意外错误发生在邮件发送函数中: {e}")
        print(traceback.format_exc())