from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from notifications.service import send_order_notification
from notifications.models import NotificationLog
from django.utils import timezone

class Command(BaseCommand):
    help = 'Send Royal Fort Biryani reopening notifications to users'

    def handle(self, *args, **options):
        # Notification content
        notification_title = "The Wait is Over ...!"
        notification_body = """Your favourite biryani is back! 
We're opening today from 12:00 PM onwards. 
Biryani available: 11:00 AM - 3:00 PM & 7:00 PM - 10:00 PM

Order now and enjoy the royal taste!"""

        email_subject = "The Royal Fort Biryani is Back in Sricity!"
        
        # QR code image URL (UPDATE THIS TO YOUR PUBLICLY ACCESSIBLE URL)
        # Replace YOUR_DOMAIN with your actual domain name
        qr_image_url = "https://dev-kirazee.zdotapps.in/kirazee/media/kirazee_biriyani_qr.jpg"

        # User data from the query
        user_data = [
            ('14772', 'Bhargava Guduru', '7075787677', 'guduribhargava@gmail.com'),
            ('14808', 'Soundarya Ravoori', '9515315573', 'soundaryaravoori297@gmail.com'),
            ('14810', 'Rohith Gundreddy', '8008318764', 'ggrohith210@gmail.com'),
            ('14815', 'Arvind Jeenoor', '9945427112', 'arvind@station-s.org'),
            ('14818', 'Vinay Y', '8464805357', 'vinay.y@station-s.org'),
            ('14827', 'Manisha Singh', '6300000030', 'manisha@gmail.com'),
            ('14846', 'Thanishka T', '6309680747', 'thanishka.t@station-s.org'),
            ('14848', 'Likhithaaa Kusam', '9949374899', 'likhitha.k@station-s.org'),
            ('14852', 'Surya Sujit', '9949721022', 'hdud@gmail.com'),
            ('14856', 'Priya S', '9444735554', 'anoyr4718@gmail.com'),
            ('14858', 'SRINU TIRUMANISETTI', '7207808961', 'srinutirumanisetti@gmail.com'),
            ('14861', 'Raghuraman M', '7338070765', 'raguramaneraman@gmail.con'),
            ('14864', 'Manjunath Navalagi', '9177613983', 'hero9062@gmail.com'),
            ('14865', 'Sujith R', '9032319509', 'sujith.r24@iiits.in'),
            ('14867', 'Rohin Sai Bhogadi', '8019722677', 'rohinsaib@gmail.com'),
            ('14868', 'Sharan K', '9843791346', 'yeahpleasedontaskme@gmail.com'),
            ('14870', 'Pushpraj Chauhan', '8734033387', 'pushparaj.chauhan@gmail.com'),
            ('14871', 'Yagnesh Kumar Koduru', '9603370777', 'koduruyagneshkumar0106@gmail.com'),
            ('14872', 'Shashank Mudavath', '7702018227', 'shashank4227@gmail.com'),
            ('14873', 'Chella Anand', '9014353077', 'anandchella99@gmail.com'),
            ('14875', 'Chakradhar Chowdavarapu', '8121566004', 'chowdavarapuchakradhar@gmail.com'),
            ('14876', 'Vipul Chetan', '9666999859', 'vcmaheswara@gmail.com'),
            ('14878', 'SHAMS Shams', '8328574830', 'syedshamsalam.bukhari@gmail.com'),
            ('14879', 'Tanesh Ashan', '9067519449', 'tanesh753@gmail.com'),
            ('14880', 'Iniyan G', '8297223342', 'iniyan.g@rockworthindia.com'),
            ('14881', 'Tamil Selvam', '8686271239', 'tamilselvamf9@gmail.com'),
            ('14884', 'Mahendra Varma', '9492803333', 'varmaarchitect05@gmail.com'),
            ('14887', 'Yedukondalu N', '9493486967', 'yedu707@gmail.com'),
            ('14888', 'Chandana Sri', '9234568529', 'chan@gmail.com'),
            ('14890', 'Gangasani Manikanta', '9951803640', 'gmanikantagangasani@gmail.com'),
            ('14891', 'Yashwanth S', '6369096042', 'yashwanths2709@gmail.com'),
            ('14892', 'NAGENDRA GUNAKALA', '9492658432', 'gnrao232@gmail.com'),
            ('14894', 'Sagar N', '8519825115', 'sagar.n@station-s.org'),
            ('14897', 'santhi ', '9959819239', 'santhi@gmail.com'),
            ('14899', 'HARISH RAGAVENDER', '8940802672', 'harish8940swiss@gmail.com'),
            ('14900', 'Sameer Ahmad', '9054319861', '190420109041.el19s1@scet.ac.in'),
            ('14904', 'Ekanth ', '6303467185', 'ekanth395@gmail.com'),
            ('14905', 'Nagaraj A S', '9500042080', 'nagaraj812@yahoo.com'),
            ('14906', 'Murugan S', '7904939600', 'murugan.s22@iiits.in'),
            ('14907', 'Sanjay Reddy', '9494833033', 'kskreddy82@gmail.com'),
            ('14909', 'Keerthi Kanasani', '6304516267', 'keerthikanasani2002@gmail.com'),
            ('14910', 'Rahul Reddy', '9100778777', 'Rahul16red@gmail.com'),
        ]

        self.stdout.write(f"Starting notification campaign at {timezone.now()}")
        self.stdout.write(f"Total users: {len(user_data)}")
        self.stdout.write("-" * 60)

        success_count = 0
        failed_count = 0
        email_success_count = 0
        email_failed_count = 0

        for user_info in user_data:
            user_id_str, name, phone, email = user_info
            user_id = int(user_id_str)

            self.stdout.write(f"Processing user {user_id}: {name} ({email})")

            # Send push notification
            try:
                fcm_id = send_order_notification(
                    user_id=user_id,
                    title=notification_title,
                    body=notification_body,
                    data={"type": "BUSINESS_REOPENING", "business_name": "The Royal Fort Biryani"},
                    image_url=qr_image_url
                )

                if fcm_id:
                    self.stdout.write(f"  ✅ Push notification sent (FCM ID: {fcm_id})")
                    success_count += 1
                else:
                    self.stdout.write(f"  ❌ Push notification failed (no token or other error)")
                    failed_count += 1

            except Exception as e:
                self.stdout.write(f"  ❌ Push notification error: {str(e)}")
                failed_count += 1

            # Send email notification directly using provided email
            try:
                if email and '@' in email:
                    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', None) or 'no-reply@kirazee.local'
                    
                    # Create HTML email content
                    html_content = f"""
                    <html>
                    <head>
                        <style>
                            body {{ font-family: Arial, sans-serif; background-color: #f5f7fb; margin: 0; padding: 20px; }}
                            .container {{ max-width: 640px; margin: 0 auto; background: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 6px 24px rgba(0,0,0,0.06); }}
                            .header {{ background: linear-gradient(135deg,#111827,#1f2937); padding: 24px 28px; }}
                            .header-brand {{ font-size: 18px; letter-spacing: .4px; color: #9ca3af; margin-bottom: 4px; }}
                            .header-title {{ font-size: 22px; font-weight: 700; color: #fff; }}
                            .content {{ padding: 28px; }}
                            .content-body {{ font-size: 16px; color: #374151; line-height: 1.6; white-space: pre-line; margin-bottom: 20px; }}
                            .qr-image {{ text-align: center; margin: 20px 0; }}
                            .qr-image img {{ max-width: 200px; height: auto; border: 1px solid #e5e7eb; border-radius: 8px; }}
                            .footer {{ padding: 18px 28px; border-top: 1px solid #eef2f7; color: #6b7280; font-size: 12px; }}
                        </style>
                    </head>
                    <body>
                        <div class="container">
                            <div class="header">
                                <div class="header-brand">{email_subject}</div>
                                <div class="header-title">The Wait is Over..!</div>
                            </div>
                            <div class="content">
                                <div class="content-body">{notification_body}</div>
                                <div class="qr-image">
                                    <img src="{qr_image_url}" alt="QR Code for Ordering" />
                                </div>
                            </div>
                            <div class="footer">
                                This is an automated message from Kirazee. Please do not reply.
                            </div>
                        </div>
                    </body>
                    </html>
                    """
                    
                    sent_count = send_mail(
                        email_subject, 
                        notification_body, 
                        from_email, 
                        [email], 
                        fail_silently=False, 
                        html_message=html_content
                    )
                    
                    # Log the email notification
                    NotificationLog.objects.create(
                        user_id=user_id,
                        title=email_subject,
                        body=notification_body,
                        data={"type": "BUSINESS_REOPENING", "business_name": "The Royal Fort Biryani", "channel": "email"},
                        status='sent' if sent_count > 0 else 'failed',
                        delivered_at=timezone.now() if sent_count > 0 else None,
                    )
                    
                    if sent_count > 0:
                        self.stdout.write(f"  ✅ Email sent successfully to {email}")
                        email_success_count += 1
                    else:
                        self.stdout.write(f"  ❌ Email failed to {email}")
                        email_failed_count += 1
                else:
                    self.stdout.write(f"  ❌ Invalid email address: {email}")
                    email_failed_count += 1
                    
            except Exception as e:
                self.stdout.write(f"  ❌ Email error for {email}: {str(e)}")
                email_failed_count += 1

            self.stdout.write("")

        # Summary
        self.stdout.write("=" * 60)
        self.stdout.write("CAMPAIGN SUMMARY")
        self.stdout.write("=" * 60)
        self.stdout.write(f"Total users processed: {len(user_data)}")
        self.stdout.write(f"Push notifications:")
        self.stdout.write(f"  ✅ Success: {success_count}")
        self.stdout.write(f"  ❌ Failed: {failed_count}")
        self.stdout.write(f"Email notifications:")
        self.stdout.write(f"  ✅ Success: {email_success_count}")
        self.stdout.write(f"  ❌ Failed: {email_failed_count}")
        self.stdout.write(f"Overall success rate: {((success_count + email_success_count) / (len(user_data) * 2)) * 100:.1f}%")
        self.stdout.write(f"Completed at: {timezone.now()}")
