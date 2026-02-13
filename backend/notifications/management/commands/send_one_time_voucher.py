from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from datetime import datetime, timedelta
import uuid

class Command(BaseCommand):
    help = 'Send a one-time voucher to specific email without saving to database'

    def handle(self, *args, **options):
        # Target user details
        user_id = 14772
        target_email = "guduribhargava@gmail.com"
        user_name = "Bhargava Guduru"
        
        # Generate voucher details
        voucher_code = f"VOUCHER{uuid.uuid4().hex[:8].upper()}"
        discount_value = "20%"  # 20% discount
        valid_until = (datetime.now() + timedelta(days=30)).strftime("%d %b %Y")
        min_order_value = "₹299"
        
        # Email content
        subject = "🎉 Exclusive Voucher from Kirazee - Limited Time Offer!"
        
        # HTML email template
        html_body = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Exclusive Voucher - Kirazee</title>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
                .voucher {{ background: #f8f9fa; border: 2px dashed #667eea; padding: 30px; text-align: center; margin: 20px 0; border-radius: 10px; }}
                .voucher-code {{ font-size: 32px; font-weight: bold; color: #667eea; letter-spacing: 2px; margin: 20px 0; }}
                .terms {{ background: #f1f3f4; padding: 20px; border-radius: 0 0 10px 10px; font-size: 14px; }}
                .footer {{ text-align: center; margin-top: 30px; color: #666; font-size: 12px; }}
                .btn {{ display: inline-block; padding: 12px 30px; background: #667eea; color: white; text-decoration: none; border-radius: 25px; margin: 20px 0; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🎉 Exclusive Voucher!</h1>
                    <p>A special gift just for you from Kirazee</p>
                </div>
                
                <div style="padding: 20px; background: white;">
                    <h2>Hello {user_name},</h2>
                    <p>We're excited to offer you this exclusive voucher as a special treat!</p>
                    
                    <div class="voucher">
                        <h3>🎁 Your Special Voucher</h3>
                        <div class="voucher-code">{voucher_code}</div>
                        <p><strong>Discount:</strong> {discount_value} OFF</p>
                        <p><strong>Valid until:</strong> {valid_until}</p>
                        <p><strong>Minimum order:</strong> {min_order_value}</p>
                    </div>
                    
                    <h3>How to Use:</h3>
                    <ol>
                        <li>Shop your favorite items on Kirazee</li>
                        <li>Enter the voucher code at checkout</li>
                        <li>Enjoy your {discount_value} discount!</li>
                    </ol>
                </div>
                
                <div class="terms">
                    <h4>Terms & Conditions:</h4>
                    <ul>
                        <li>Valid until {valid_until}</li>
                        <li>Minimum order value of {min_order_value} applies</li>
                        <li>Cannot be combined with other offers</li>
                        <li>One-time use only</li>
                        <li>Kirazee reserves the right to modify/cancel the offer</li>
                    </ul>
                </div>
                
                <div class="footer">
                    <p>This is a special one-time voucher sent exclusively to you.</p>
                    <p>© 2024 Kirazee. All rights reserved.</p>
                    <p>If you didn't expect this email, please contact our support team.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Plain text version
        text_body = f"""
        EXCLUSIVE VOUCHER FROM KIRAZEE
        
        Hello {user_name},
        
        Here's your special voucher code:
        
        VOUCHER CODE: {voucher_code}
        DISCOUNT: {discount_value} OFF
        VALID UNTIL: {valid_until}
        MINIMUM ORDER: {min_order_value}
        
        How to use:
        1. Shop on Kirazee
        2. Enter the code at checkout
        3. Enjoy your discount!
        
        Terms & Conditions:
        - Valid until {valid_until}
        - Minimum order of {min_order_value} applies
        - Cannot be combined with other offers
        - One-time use only
        - Kirazee reserves the right to modify/cancel the offer
        
        This is a special one-time voucher sent exclusively to you.
        © 2024 Kirazee. All rights reserved.
        """
        
        try:
            # Send email
            from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@kirazee.local')
            sent_count = send_mail(
                subject=subject,
                message=text_body,
                from_email=from_email,
                recipient_list=[target_email],
                fail_silently=False,
                html_message=html_body
            )
            
            if sent_count > 0:
                self.stdout.write(self.style.SUCCESS(f'✅ SUCCESS: Voucher sent to {target_email}'))
                self.stdout.write(self.style.SUCCESS(f'📧 Voucher Code: {voucher_code}'))
                self.stdout.write(self.style.SUCCESS(f'💰 Discount: {discount_value}'))
                self.stdout.write(self.style.SUCCESS(f'📅 Valid Until: {valid_until}'))
                self.stdout.write(self.style.SUCCESS(f'👤 User ID: {user_id}'))
                self.stdout.write(self.style.SUCCESS('📊 Email sent successfully (not saved to database)'))
            else:
                self.stdout.write(self.style.ERROR('❌ FAILED: Email could not be sent'))
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'❌ ERROR: {str(e)}'))
