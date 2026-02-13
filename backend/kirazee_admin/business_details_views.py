from django.shortcuts import render
from django.http import JsonResponse
from django.db import connection
from django.db.utils import ProgrammingError, OperationalError
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
import json
import logging
from types import SimpleNamespace
from .models import BusinessProfile, BusinessAlert, BusinessPerformanceMetrics, BusinessOwnerDetails
from kirazee_app.models import Business, Registration, BusinessFinancial
from business.models import MenuItems, BOM, FashionProduct, FashionProductVariant
from consumer.gro_models import GroceriesProducts, GroceriesProductVariants
from delivery.models import DeliveryPartner
from consumer.models import Payments, DeliveryCharges, PointsConfiguration, BusinessOrderTypes
from datetime import date, timedelta

logger = logging.getLogger(__name__)


# ============================================================================
# COMPREHENSIVE BUSINESS DETAILS API
# ============================================================================

class BusinessDetailsView(APIView):
    """
    Get comprehensive business details for Swiggy-style admin panel
    GET /api/v1/admin/businesses/{business_id}/details/
    """
    permission_classes = []
    
    def get(self, request, business_id):
        try:
            # Get basic business information
            try:
                business = Business.objects.get(business_id=business_id)
            except Business.DoesNotExist:
                return Response({
                    'success': False,
                    'message': 'Business not found'
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Get or create related profiles
            try:
                profile, created = BusinessProfile.objects.get_or_create(
                    business=business,
                    defaults={
                        'outlet_code': f'OUT{business_id.zfill(6)}',
                        'outlet_name': business.businessName,
                        'business_category_detailed': business.businessCategory,
                    }
                )
            except Exception as e:
                logger.error(f"BusinessProfile table missing or error: {e}")
                profile = SimpleNamespace(
                    outlet_code=f'OUT{business_id.zfill(6)}',
                    outlet_name=business.businessName,
                    business_category_detailed=business.businessCategory,
                    business_type_detailed=None,
                    kitchen_type=None,
                    operational_status='active',
                    closure_reason=None,
                    closure_notes=None,
                    hygiene_rating=None,
                    quality_score=None,
                    reliability_score=None,
                    max_orders_per_hour=None,
                    avg_prep_time_minutes=None,
                    kitchen_capacity=None,
                )

            
            # Get owner details
            owner_details = None
            try:
                try:
                    owner_details = BusinessOwnerDetails.objects.get(business=business)
                except BusinessOwnerDetails.DoesNotExist:
                    registration = Registration.objects.filter(user_id=business.business_id).first()
                    if registration:
                        try:
                            owner_details = BusinessOwnerDetails.objects.create(
                                business=business,
                                owner_name=f"{registration.firstName} {registration.lastName}",
                                owner_email=registration.emailID,
                                owner_phone=registration.mobileNumber,
                            )
                        except Exception:
                            owner_details = SimpleNamespace(
                                owner_name=f"{registration.firstName} {registration.lastName}",
                                owner_email=registration.emailID,
                                owner_phone=registration.mobileNumber,
                                owner_alternate_phone=None,
                                kyc_status='pending',
                                pan_number=None,
                                pan_status='pending',
                                bank_name=None,
                                account_number=None,
                                ifsc_code=None,
                                bank_status='pending',
                                kyc_completed_at=None,
                            )
            except Exception as e:
                logger.error(f"Error fetching owner details: {e}")
                try:
                    registration = Registration.objects.filter(user_id=business.business_id).first()
                    if registration:
                        owner_details = SimpleNamespace(
                            owner_name=f"{registration.firstName} {registration.lastName}",
                            owner_email=registration.emailID,
                            owner_phone=registration.mobileNumber,
                            owner_alternate_phone=None,
                            kyc_status='pending',
                            pan_number=None,
                            pan_status='pending',
                            bank_name=None,
                            account_number=None,
                            ifsc_code=None,
                            bank_status='pending',
                            kyc_completed_at=None,
                        )
                except Exception as e2:
                    logger.error(f"Error fetching registration as fallback: {e2}")
            
            # Get active alerts
            alerts = []
            try:
                alerts = list(
                    BusinessAlert.objects.filter(
                        business=business,
                        is_active=True,
                        is_resolved=False
                    ).order_by('-created_at')
                )
            except Exception as e:
                logger.error(f"Error fetching alerts: {e}")
            
            # Get performance metrics (last 30 days)
            thirty_days_ago = date.today() - timedelta(days=30)
            performance_metrics = []
            try:
                performance_metrics = list(
                    BusinessPerformanceMetrics.objects.filter(
                        business=business,
                        date__gte=thirty_days_ago
                    ).order_by('-date')
                )
            except Exception as e:
                logger.error(f"Error fetching performance metrics: {e}")
            
            # Calculate aggregated metrics
            total_orders = sum(m.total_orders for m in performance_metrics)
            total_revenue = sum(m.gross_revenue for m in performance_metrics)
            avg_completion_rate = sum(m.completion_rate for m in performance_metrics) / len(performance_metrics) if performance_metrics else 0
            valid_ratings = [m.customer_rating for m in performance_metrics if m.customer_rating]
            avg_rating = sum(valid_ratings) / len(valid_ratings) if valid_ratings else 0
            
            # Determine scope (include sub-branches)
            scope_ids = [business.business_id]
            branches = []
            try:
                if (business.level or '').strip().lower() == 'master':
                    branches = Business.objects.filter(master=business.business_id).values(
                        'business_id', 'businessName', 'city', 'state', 'status'
                    )
                    scope_ids.extend([b['business_id'] for b in branches])
            except Exception:
                pass
            
            # Get recent orders (last 10)
            recent_orders = []
            try:
                with connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT order_id, status, total_amount, created_at, user_id
                        FROM orders 
                        WHERE business_id = %s 
                        ORDER BY created_at DESC 
                        LIMIT 10
                    """, [business_id])
                    orders_data = cursor.fetchall()
                    
                    for order in orders_data:
                        recent_orders.append({
                            'order_id': order[0],
                            'status': order[1],
                            'amount': float(order[2]) if order[2] else 0,
                            'created_at': order[3].isoformat() if order[3] else None,
                            'user_id': order[4]
                        })
            except Exception as e:
                logger.error(f"Error fetching recent orders: {e}")
            
            # Menu Management: full lists
            menu_items_count = 0
            menu_items = []
            grocery_products = []
            fashion_products = []
            try:
                menu_qs = MenuItems.objects.filter(business_id__business_id__in=scope_ids, status=True)
                menu_items_count = menu_qs.count()
                for m in menu_qs.only('item_id', 'item_name', 'item_category', 'size_label', 'selling_price', 'is_active', 'status', 'item_image', 'updated_at', 'business_id'):
                    menu_items.append({
                        'item_id': m.item_id,
                        'business_id': getattr(getattr(m, 'business_id', None), 'business_id', None),
                        'name': m.item_name,
                        'category': m.item_category,
                        'size_label': m.size_label,
                        'price': float(m.selling_price) if m.selling_price is not None else None,
                        'is_active': bool(m.is_active),
                        'status': bool(m.status),
                        'image': (m.item_image.url if getattr(m.item_image, 'url', None) else str(m.item_image) if m.item_image else None),
                        'updated_at': m.updated_at.isoformat() if m.updated_at else None,
                    })
            except Exception as e:
                logger.error(f"Error fetching menu items: {e}")

            try:
                gp_qs = GroceriesProducts.objects.filter(business__business_id__in=scope_ids)
                product_ids = list(gp_qs.values_list('product_id', flat=True))
                variants_map = {}
                if product_ids:
                    for v in GroceriesProductVariants.objects.filter(product_id__in=product_ids):
                        variants_map.setdefault(v.product_id, []).append({
                            'variant_id': v.variant_id,
                            'sku': v.sku,
                            'size': v.size,
                            'net_weight': v.net_weight,
                            'net_weight_unit': v.net_weight_unit,
                            'price': float(v.selling_price) if v.selling_price is not None else None,
                            'stock': v.stock,
                            'is_active': bool(v.is_active),
                        })
                for p in gp_qs.only('product_id', 'product_name', 'category_id', 'main_image', 'business'):
                    grocery_products.append({
                        'product_id': p.product_id,
                        'business_id': getattr(getattr(p, 'business', None), 'business_id', None),
                        'name': p.product_name,
                        'category_id': getattr(p, 'category_id', None),
                        'image': p.main_image,
                        'variants': variants_map.get(p.product_id, []),
                    })
            except Exception as e:
                logger.error(f"Error fetching grocery products: {e}")

            try:
                fp_qs = FashionProduct.objects.filter(business_id__business_id__in=scope_ids, is_active=True).select_related('category')
                product_ids = list(fp_qs.values_list('product_id', flat=True))
                variants_map = {}
                if product_ids:
                    for v in FashionProductVariant.objects.filter(product_id__in=product_ids):
                        variants_map.setdefault(v.product_id, []).append({
                            'variant_id': v.variant_id,
                            'sku': v.sku,
                            'size': v.size,
                            'color': v.color,
                            'material': v.material,
                            'gender': v.gender,
                            'price': float(v.selling_price) if v.selling_price is not None else None,
                            'mrp': float(v.mrp) if getattr(v, 'mrp', None) is not None else None,
                            'stock': v.stock,
                            'stock_qty': v.stock_qty,
                            'is_active': bool(v.is_active),
                        })
                for p in fp_qs.only('product_id', 'name', 'category', 'subcategory', 'main_image', 'business_id'):
                    fashion_products.append({
                        'product_id': p.product_id,
                        'business_id': getattr(getattr(p, 'business_id', None), 'business_id', None),
                        'name': p.name,
                        'category_id': getattr(p, 'category_id', None),
                        'category_name': getattr(getattr(p, 'category', None), 'category_name', None),
                        'subcategory_id': getattr(p, 'subcategory', None),
                        'image': p.main_image,
                        'variants': variants_map.get(p.product_id, []),
                    })
            except Exception as e:
                logger.error(f"Error fetching fashion products: {e}")

            # Delivery fleet information
            delivery_fleet = {
                'total_partners': 0,
                'available': 0,
                'on_delivery': 0,
                'offline': 0,
                'partners': []
            }
            try:
                partners = DeliveryPartner.objects.filter(business_id__in=scope_ids)
                delivery_fleet['total_partners'] = partners.count()
                delivery_fleet['available'] = partners.filter(status='available').count()
                delivery_fleet['on_delivery'] = partners.filter(status='on_delivery').count()
                delivery_fleet['offline'] = partners.filter(status='offline').count()
                for p in partners.only('user', 'vehicle_type', 'vehicle_number', 'phone_number', 'status', 'latitude', 'longitude'):
                    delivery_fleet['partners'].append({
                        'user_id': getattr(getattr(p, 'user', None), 'user_id', None),
                        'vehicle_type': p.vehicle_type,
                        'vehicle_number': p.vehicle_number,
                        'phone_number': p.phone_number,
                        'status': p.status,
                        'location': {'lat': p.latitude, 'lng': p.longitude} if (p.latitude is not None and p.longitude is not None) else None,
                    })
            except Exception as e:
                logger.error(f"Error fetching delivery fleet: {e}")

            # Offers & promotions (minimal)
            offers = []
            try:
                if scope_ids:
                    placeholders = ','.join(['%s'] * len(scope_ids))
                    with connection.cursor() as cursor:
                        cursor.execute(
                            f"""
                            SELECT promo_id, business_id, offer_type, title, description, discount_percentage, discount_amount,
                                   original_price, offer_price, valid_from, valid_to, is_active, is_approved
                            FROM promotional_offers
                            WHERE business_id IN ({placeholders})
                            ORDER BY valid_from DESC
                            LIMIT 50
                            """,
                            scope_ids
                        )
                        for r in cursor.fetchall():
                            offers.append({
                                'promo_id': r[0], 'business_id': r[1], 'offer_type': r[2], 'title': r[3], 'description': r[4],
                                'discount_percentage': float(r[5]) if r[5] is not None else None,
                                'discount_amount': float(r[6]) if r[6] is not None else None,
                                'original_price': float(r[7]) if r[7] is not None else None,
                                'offer_price': float(r[8]) if r[8] is not None else None,
                                'valid_from': r[9].isoformat() if r[9] else None,
                                'valid_to': r[10].isoformat() if r[10] else None,
                                'is_active': bool(r[11]), 'is_approved': bool(r[12])
                            })
            except Exception as e:
                logger.error(f"Error fetching offers: {e}")

            # Inventory & stock
            inventory = {
                'bom_items': [],
                'low_stock_variants': []
            }
            try:
                for b in BOM.objects.filter(business_id__business_id__in=scope_ids).only('bom_id', 'product_id', 'ingredients', 'quantity', 'unit', 'cost', 'status'):
                    inventory['bom_items'].append({
                        'bom_id': b.bom_id,
                        'menu_item_id': getattr(getattr(b, 'product_id', None), 'item_id', None),
                        'ingredients': b.ingredients,
                        'quantity': float(b.quantity) if b.quantity is not None else None,
                        'unit': b.unit,
                        'cost': float(b.cost) if b.cost is not None else None,
                        'status': bool(b.status)
                    })
            except Exception as e:
                logger.error(f"Error fetching BOM: {e}")
            try:
                low_variants = GroceriesProductVariants.objects.filter(product__business__business_id__in=scope_ids, stock__lte=5).only('variant_id', 'product', 'sku', 'stock')
                for v in low_variants:
                    inventory['low_stock_variants'].append({
                        'variant_id': v.variant_id,
                        'product_id': getattr(getattr(v, 'product', None), 'product_id', None),
                        'sku': v.sku,
                        'stock': v.stock,
                    })
            except Exception as e:
                logger.error(f"Error fetching low stock variants: {e}")

            try:
                low_fashion_variants = FashionProductVariant.objects.filter(product__business_id__business_id__in=scope_ids, stock__lte=5).only('variant_id', 'product', 'sku', 'stock')
                for v in low_fashion_variants:
                    inventory['low_stock_variants'].append({
                        'variant_id': v.variant_id,
                        'product_id': getattr(getattr(v, 'product', None), 'product_id', None),
                        'sku': v.sku,
                        'stock': v.stock,
                    })
            except Exception as e:
                logger.error(f"Error fetching low stock fashion variants: {e}")

            # Payments & settlements (summary + recent)
            payments_settlements = {
                'totals': {
                    'success_amount': 0.0,
                    'pending_amount': 0.0,
                    'failed_amount': 0.0,
                    'count_success': 0,
                    'count_pending': 0,
                    'count_failed': 0,
                },
                'recent_payments': []
            }
            try:
                pay_qs = Payments.objects.filter(business__business_id__in=scope_ids)
                payments_settlements['totals']['count_success'] = pay_qs.filter(status=Payments.Status.SUCCESS).count()
                payments_settlements['totals']['count_pending'] = pay_qs.filter(status=Payments.Status.PENDING).count()
                payments_settlements['totals']['count_failed'] = pay_qs.filter(status=Payments.Status.FAILED).count()
                # Aggregate amounts
                from django.db.models import Sum
                payments_settlements['totals']['success_amount'] = float(pay_qs.filter(status=Payments.Status.SUCCESS).aggregate(total=Sum('amount')).get('total') or 0)
                payments_settlements['totals']['pending_amount'] = float(pay_qs.filter(status=Payments.Status.PENDING).aggregate(total=Sum('amount')).get('total') or 0)
                payments_settlements['totals']['failed_amount'] = float(pay_qs.filter(status=Payments.Status.FAILED).aggregate(total=Sum('amount')).get('total') or 0)
                # Recent payments
                for p in pay_qs.order_by('-created_at')[:20]:
                    payments_settlements['recent_payments'].append({
                        'id': p.id,
                        'order_id': p.order_id,
                        'amount': float(p.amount),
                        'status': p.status,
                        'method': p.payment_method,
                        'created_at': p.created_at.isoformat() if p.created_at else None,
                    })
            except Exception as e:
                logger.error(f"Error fetching payments: {e}")

            # Consumer report (last 30 days, high level)
            consumer_report = {
                'period_days': 30,
                'total_orders': 0,
                'total_revenue': 0.0
            }
            try:
                with connection.cursor() as cursor:
                    placeholders = ','.join(['%s'] * len(scope_ids))
                    cursor.execute(
                        f"""
                        SELECT COUNT(*), COALESCE(SUM(final_amount),0)
                        FROM orders
                        WHERE business_id IN ({placeholders}) AND created_at >= (NOW() - INTERVAL 30 DAY)
                        """,
                        scope_ids
                    )
                    row1 = cursor.fetchone() or (0, 0)
                    cursor.execute(
                        f"""
                        SELECT COUNT(*), COALESCE(SUM(total_amount),0)
                        FROM Groceries_orders
                        WHERE business_id IN ({placeholders}) AND created_at >= (NOW() - INTERVAL 30 DAY)
                        """,
                        scope_ids
                    )
                    row2 = cursor.fetchone() or (0, 0)
                    consumer_report['total_orders'] = int(row1[0] or 0) + int(row2[0] or 0)
                    consumer_report['total_revenue'] = float(row1[1] or 0) + float(row2[1] or 0)
            except Exception as e:
                logger.error(f"Error computing consumer report: {e}")

            # Business settings/configurations
            business_settings = {
                'delivery_charges': None,
                'points_configuration': None,
                'order_types': None
            }
            try:
                dc = DeliveryCharges.objects.filter(business_id__business_id=business.business_id).first()
                if dc:
                    business_settings['delivery_charges'] = {
                        'delivery_id': dc.delivery_id,
                        'base_charge': float(getattr(dc, 'base_charge', 0) or 0),
                        'free_delivery_above': float(getattr(dc, 'free_delivery_above', 0) or 0),
                        'distance_slabs': getattr(dc, 'distance_slabs', None),
                        'is_active': bool(getattr(dc, 'is_active', True)),
                    }
            except Exception as e:
                logger.error(f"Error fetching delivery charges: {e}")
            try:
                pc = PointsConfiguration.objects.filter(business_id__business_id=business.business_id, is_active=True).first()
                if pc:
                    business_settings['points_configuration'] = {
                        'points_per_rupee_spent': float(getattr(pc, 'points_per_rupee_spent', 0) or 0),
                        'points_per_rupee_value': float(getattr(pc, 'points_per_rupee_value', 0) or 0),
                        'min_order_amount': float(getattr(pc, 'min_order_amount', 0) or 0),
                        'max_points_per_order': getattr(pc, 'max_points_per_order', None),
                    }
            except Exception as e:
                logger.error(f"Error fetching points configuration: {e}")
            try:
                bot = BusinessOrderTypes.objects.filter(business__business_id=business.business_id, is_active=True).first()
                if bot:
                    business_settings['order_types'] = getattr(bot, 'order_types', None)
            except Exception as e:
                logger.error(f"Error fetching order types: {e}")

            # Financials (replace compliance in response)
            financials = None
            try:
                bf = BusinessFinancial.objects.filter(business=business).first()
                if bf:
                    financials = {
                        'owner_pan': bf.owner_pan,
                        'gstin': bf.gstin,
                        'ifsc_code': bf.ifsc_code,
                        'account_number': bf.account_number,
                        'razor_pay_key_id': bf.razor_pay_key_id,
                        'razor_pay_key_code': bf.razor_pay_key_code,
                        'razor_webhook_secret': bf.razor_webhook_secret,
                        'fssai_certification_number': bf.fssai_certification_number,
                        'updated_at': bf.updated_at.isoformat() if bf.updated_at else None,
                    }
            except Exception as e:
                logger.error(f"Error fetching business financials: {e}")
            
            # Compile comprehensive response
            response_data = {
                'success': True,
                'business_details': {
                    # 1. Basic Business Information
                    'basic_info': {
                        'business_id': business.business_id,
                        'business_name': business.businessName,
                        'outlet_code': profile.outlet_code,
                        'outlet_name': profile.outlet_name,
                        'business_category': business.businessCategory,
                        'business_category_detailed': profile.business_category_detailed,
                        'business_type': business.businessType,
                        'business_type_detailed': profile.business_type_detailed,
                        'kitchen_type': profile.kitchen_type,
                        'email': business.businessEmail,
                        'phone': business.businessNumber,
                        'whatsapp': business.businessWhatsapp,
                        'address': business.address,
                        'city': business.city,
                        'state': business.state,
                        'pincode': business.pincode,
                        'latitude': float(business.latitude) if business.latitude else None,
                        'longitude': float(business.longitude) if business.longitude else None,
                        'created_at': business.created_at.isoformat(),
                        'is_verified': business.is_verified,
                        'payment_status': business.paymentstatus,
                    },
                    
                    # 2. Status Indicators
                    'status_info': {
                        'operational_status': profile.operational_status,
                        'closure_reason': profile.closure_reason,
                        'closure_notes': profile.closure_notes,
                        'is_active': business.status,
                        'hygiene_rating': float(profile.hygiene_rating) if profile.hygiene_rating else None,
                        'quality_score': float(profile.quality_score) if profile.quality_score else None,
                        'reliability_score': float(profile.reliability_score) if profile.reliability_score else None,
                    },
                    
                    # 3. Owner & Admin Details
                    'owner_details': {
                        'owner_name': owner_details.owner_name if owner_details else None,
                        'owner_email': owner_details.owner_email if owner_details else None,
                        'owner_phone': owner_details.owner_phone if owner_details else None,
                        'owner_alternate_phone': owner_details.owner_alternate_phone if owner_details else None,
                        'kyc_status': owner_details.kyc_status if owner_details else 'pending',
                        'pan_number': owner_details.pan_number if owner_details else None,
                        'pan_status': owner_details.pan_status if owner_details else 'pending',
                        'bank_name': owner_details.bank_name if owner_details else None,
                        'account_number': owner_details.account_number if owner_details else None,
                        'ifsc_code': owner_details.ifsc_code if owner_details else None,
                        'bank_status': owner_details.bank_status if owner_details else 'pending',
                        'kyc_completed_at': owner_details.kyc_completed_at.isoformat() if owner_details and owner_details.kyc_completed_at else None,
                    },
                    
                    # 4. Financials (from business_financials)
                    'financials': financials,
                    
                    # 5. Order & Sales Analytics (30 days)
                    'analytics': {
                        'period_days': 30,
                        'total_orders': total_orders,
                        'total_revenue': float(total_revenue),
                        'average_order_value': float(total_revenue / total_orders) if total_orders > 0 else 0,
                        'completion_rate': float(avg_completion_rate),
                        'customer_rating': float(avg_rating),
                        'menu_items_count': menu_items_count,
                        'max_orders_per_hour': profile.max_orders_per_hour,
                        'avg_prep_time_minutes': profile.avg_prep_time_minutes,
                        'kitchen_capacity': profile.kitchen_capacity,
                    },
                    
                    # 6. Menu Management (full data)
                    'menu_management': {
                        'menu_items': menu_items,
                        'grocery_products': grocery_products,
                        'fashion_products': fashion_products
                    },
                    
                    # 7. System Flags & Alerts
                    'alerts': [
                        {
                            'id': alert.id,
                            'alert_type': alert.alert_type,
                            'severity': alert.severity,
                            'title': alert.title,
                            'message': alert.message,
                            'created_at': alert.created_at.isoformat(),
                            'alert_data': alert.alert_data,
                        }
                        for alert in alerts
                    ],
                    
                    # 8. Recent Orders
                    'recent_orders': recent_orders,
                    
                    # 9. Branch Information and scope
                    'branches': list(branches),
                    'scope_business_ids': scope_ids,

                    # 10. Delivery Fleet
                    'delivery_fleet': delivery_fleet,

                    # 11. Offers & Promotions
                    'offers': offers,

                    # 12. Inventory & Stock
                    'inventory': inventory,

                    # 13. Payments & Settlements
                    'payments_settlements': payments_settlements,

                    # 14. Consumer Report (last 30 days)
                    'consumer_report': consumer_report,

                    # 15. Business Settings / Configurations
                    'business_settings': business_settings,
                }
            }
            
            return Response(response_data, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error fetching business details: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error fetching business details: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class BusinessAlertsView(APIView):
    """
    Manage business alerts
    GET /api/v1/admin/businesses/{business_id}/alerts/
    POST /api/v1/admin/businesses/{business_id}/alerts/
    """
    permission_classes = []
    
    def get(self, request, business_id):
        try:
            alerts_data = []
            try:
                alerts = list(
                    BusinessAlert.objects.filter(
                        business_id=business_id
                    ).order_by('-created_at')
                )
            except Exception as e:
                logger.error(f"Error fetching business alerts (likely missing table): {str(e)}")
                alerts = []

            for alert in alerts:
                alerts_data.append({
                    'id': alert.id,
                    'alert_type': alert.alert_type,
                    'severity': alert.severity,
                    'title': alert.title,
                    'message': alert.message,
                    'is_active': alert.is_active,
                    'is_resolved': alert.is_resolved,
                    'resolved_at': alert.resolved_at.isoformat() if alert.resolved_at else None,
                    'resolved_by': alert.resolved_by,
                    'resolution_notes': alert.resolution_notes,
                    'alert_data': alert.alert_data,
                    'auto_generated': alert.auto_generated,
                    'created_at': alert.created_at.isoformat(),
                })
            
            return Response({
                'success': True,
                'alerts': alerts_data
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error fetching business alerts: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error fetching alerts: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request, business_id):
        try:
            data = request.data
            
            # Validate required fields
            required_fields = ['alert_type', 'severity', 'title', 'message']
            for field in required_fields:
                if not data.get(field):
                    return Response({
                        'success': False,
                        'message': f'Field "{field}" is required'
                    }, status=status.HTTP_400_BAD_REQUEST)
            
            # Create alert
            try:
                alert = BusinessAlert.objects.create(
                    business_id=business_id,
                    alert_type=data['alert_type'],
                    severity=data['severity'],
                    title=data['title'],
                    message=data['message'],
                    alert_data=data.get('alert_data'),
                    auto_generated=data.get('auto_generated', False)
                )
            except Exception as e:
                logger.error(f"Error creating business alert (likely missing table): {str(e)}")
                return Response({
                    'success': False,
                    'message': 'Alerts storage unavailable'
                }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            
            return Response({
                'success': True,
                'message': 'Alert created successfully',
                'alert_id': alert.id
            }, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Error creating business alert: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error creating alert: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class BusinessAlertResolveView(APIView):
    """
    Resolve a business alert
    PATCH /api/v1/admin/businesses/{business_id}/alerts/{alert_id}/resolve/
    """
    permission_classes = []
    
    def patch(self, request, business_id, alert_id):
        try:
            data = request.data
            
            try:
                alert = BusinessAlert.objects.get(
                    id=alert_id,
                    business_id=business_id
                )
            except BusinessAlert.DoesNotExist:
                return Response({
                    'success': False,
                    'message': 'Alert not found'
                }, status=status.HTTP_404_NOT_FOUND)
            except Exception as e:
                logger.error(f"Error accessing business alerts (likely missing table): {str(e)}")
                return Response({
                    'success': False,
                    'message': 'Alerts storage unavailable'
                }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            
            # Update alert resolution
            alert.is_resolved = True
            alert.is_active = False
            alert.resolved_at = timezone.now()
            alert.resolved_by = data.get('resolved_by', 'admin')
            alert.resolution_notes = data.get('resolution_notes', '')
            try:
                alert.save()
            except Exception as e:
                logger.error(f"Error saving alert resolution (likely missing table): {str(e)}")
                return Response({
                    'success': False,
                    'message': 'Alerts storage unavailable'
                }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            
            return Response({
                'success': True,
                'message': 'Alert resolved successfully'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error resolving business alert: {str(e)}")
            return Response({
                'success': False,
                'message': f'Error resolving alert: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
