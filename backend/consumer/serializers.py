from pyexpat import model
from django.utils import timezone
from django.conf import settings
from datetime import datetime, timedelta
from rest_framework import serializers
from kirazee_app.models import BusinessFinancial, BusinessType, BusinessFeature, Business, Registration, BusinessMapping
from business.models import MenuItems, BOM, productItems
from consumer.models import MenuCart, Orders, OrderItems, WalletPoints, Coupons, CouponRules, CouponPurchases, CouponRedemptions, DeliveryCharges, PointsConfiguration, Payments


def _normalize_media_url(url: str) -> str:
    """Normalize built URLs to avoid duplicate media segments across envs.
    Examples fixed:
    - /kirazee/media/media/... -> /kirazee/media/...
    - /media/media/... -> /media/...
    """
    try:
        if not isinstance(url, str):
            return url
        # Fix common duplications regardless of host prefix
        url = url.replace('/kirazee/media/media/', '/kirazee/media/')
        url = url.replace('/media/media/', '/media/')
        return url
    except Exception:
        return url

class BusinessSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    banner_url = serializers.SerializerMethodField()

    class Meta:
        model = Business
        fields = [
            'business_id', 'business_features', 'level', 'master',
            'businessName', 'businessType', 'businessCategory',
            'businessEmail', 'businessNumber', 'businessWhatsapp',
            'description', 'logo_url', 'banner_url',  # Remove logo, banner from fields
            'business_licence', 'business_hours', 'gst_num',
            'currency', 'location', 'address', 'landmark',
            'city', 'state', 'pincode', 'contact_support',
            'contact_mobile', 'website_url', 'is_verified',
            'status', 'paymentstatus', 'latitude', 'longitude',
            'created_at', 'updated_at'
        ]

    def get_logo_url(self, obj):
        request = self.context.get('request')
        if request and obj.logo:
            # Get the relative URL and ensure it doesn't start with 'media/'
            relative_url = str(obj.logo)
            if relative_url.startswith('media/'):
                relative_url = relative_url[6:]  # Remove 'media/' prefix if present
            return request.build_absolute_uri(f'/kirazee/media/{relative_url}')
        return None

    def get_banner_url(self, obj):
        request = self.context.get('request')
        if request and obj.banner:
            # Get the relative URL and ensure it doesn't start with 'media/'
            relative_url = str(obj.banner)
            if relative_url.startswith('media/'):
                relative_url = relative_url[6:]  # Remove 'media/' prefix if present
            return request.build_absolute_uri(f'/kirazee/media/{relative_url}')
        return None

    def get_business_features(self, obj):
        """
        Fetch feature details from DB for the feature_ids stored in Business.business_features
        and return them in the format: 'FEA01 - Feature_Name'
        """
        feature_ids = obj.business_features or []
        features = BusinessFeature.objects.filter(
            feature_id__in=feature_ids,
            status=True
        ).values_list("feature_id", "details")

        # make a mapping dict {feature_id: details}
        feature_map = dict(features)

        return [
            f"{fid} - {feature_map.get(fid, 'Unknown_Feature')}"
            for fid in feature_ids
        ]

class BusinessnearbySerializer(serializers.ModelSerializer):
    business_features = serializers.SerializerMethodField()
    distance_km = serializers.SerializerMethodField()
    logo_url = serializers.SerializerMethodField()
    banner_url = serializers.SerializerMethodField()
    master_branch_name = serializers.SerializerMethodField()
    rating = serializers.SerializerMethodField()
    estimated_delivery_time = serializers.SerializerMethodField()
    sub_branches = serializers.SerializerMethodField()
    
    class Meta:
        model = Business
        fields = [
            'business_id', 'businessName', 'businessType', 'businessCategory', 'address', 'location', 
            'distance_km', 'business_features', 'latitude', 'longitude', 'logo_url', 
            'banner_url', 'master_branch_name', 'master', 'rating', 'businessNumber', 
            'businessWhatsapp', 'description', 'business_hours', 'city', 'state', 
            'pincode', 'contact_support', 'contact_mobile', 'website_url', 
            'estimated_delivery_time', 'sub_branches'
        ]
        read_only_fields = ['distance_km', 'logo_url', 'banner_url', 'master_branch_name', 'rating', 'estimated_delivery_time', 'sub_branches']
    
    def get_distance_km(self, obj):
        return getattr(obj, 'distance_km', None)
    
    def get_logo_url(self, obj):
        """Build absolute URL for business logo"""
        request = self.context.get('request')
        if request and obj.logo:
            return request.build_absolute_uri(f'/kirazee/{obj.logo}')
        return None
    
    def get_banner_url(self, obj):
        """Build absolute URL for business banner"""
        request = self.context.get('request')
        if request and obj.banner:
            return request.build_absolute_uri(f'/kirazee/{obj.banner}')
        return None
    
    def get_master_branch_name(self, obj):
        """Get master branch name if this business has a master"""
        if obj.master and obj.level != 'Master Level':
            try:
                master_business = Business.objects.get(business_id=obj.master)
                return master_business.businessName
            except Business.DoesNotExist:
                return None
        return None
    
    def get_rating(self, obj):
        """Return default rating of 4.0 for now"""
        return 4.0
    
    def get_estimated_delivery_time(self, obj):
        """Calculate estimated delivery time based on business type and distance"""
        try:
            # Base preparation time based on business type
            if obj.businessType == 'R02':  # Restaurant
                base_prep_time = 30  # 30 minutes
            elif obj.businessType == 'R01':  # Grocery
                base_prep_time = 15  # 15 minutes
            else:
                base_prep_time = 20  # Default
            
            # Calculate delivery time based on distance
            delivery_time = 0
            distance_km = getattr(obj, 'distance_km', None)
            
            if distance_km:
                # Estimate travel time (assuming 20 km/h average speed in city)
                travel_time_minutes = (distance_km / 20) * 60
                delivery_time = max(30, int(travel_time_minutes))  # Minimum 10 minutes
            else:
                delivery_time = 15  # Default delivery time if no distance
            
            total_time = base_prep_time + delivery_time
            
            def _round_to_5(n):
                return int(5 * round(float(n) / 5.0))

            # Derive a reasonable window around the estimate
            lower_buffer = max(5, int(total_time * 0.15))
            upper_buffer = max(10, int(total_time * 0.25))

            min_total_time = _round_to_5(max(5, total_time - lower_buffer))
            max_total_time = _round_to_5(total_time + upper_buffer)

            min_delivery_time = _round_to_5(max(5, delivery_time - lower_buffer))
            max_delivery_time = _round_to_5(delivery_time + upper_buffer)

            now_value = timezone.now() if getattr(settings, 'USE_TZ', False) else datetime.now()
            estimated_time = now_value + timedelta(minutes=total_time)
            estimated_from = now_value + timedelta(minutes=min_total_time)
            estimated_to = now_value + timedelta(minutes=max_total_time)

            return {
                'preparation_time_minutes': base_prep_time,
                'delivery_time_minutes': delivery_time,
                'delivery_time_minutes_min': min_delivery_time,
                'delivery_time_minutes_max': max_delivery_time,
                'total_time_minutes': total_time,
                'total_time_minutes_min': min_total_time,
                'total_time_minutes_max': max_total_time,
                'delivery_time_range': f"{min_delivery_time}-{max_delivery_time}",
                'total_time_range': f"{min_total_time}-{max_total_time}",
                'estimated_delivery_time': estimated_time.isoformat(),
                'estimated_delivery_time_formatted': estimated_time.strftime('%I:%M %p, %d %b %Y'),
                'estimated_delivery_time_from': estimated_from.isoformat(),
                'estimated_delivery_time_to': estimated_to.isoformat(),
                'estimated_delivery_time_from_formatted': estimated_from.strftime('%I:%M %p, %d %b %Y'),
                'estimated_delivery_time_to_formatted': estimated_to.strftime('%I:%M %p, %d %b %Y'),
            }
        except Exception as e:
            # Return default values if calculation fails
            base_prep_time = 10
            delivery_time = 10
            total_time = base_prep_time + delivery_time
            min_total = max(5, total_time - 5)
            max_total = total_time + 10
            now_value = timezone.now() if getattr(settings, 'USE_TZ', False) else datetime.now()
            return {
                'preparation_time_minutes': base_prep_time,
                'delivery_time_minutes': delivery_time,
                'delivery_time_minutes_min': max(5, delivery_time - 5),
                'delivery_time_minutes_max': delivery_time + 10,
                'total_time_minutes': total_time,
                'total_time_minutes_min': min_total,
                'total_time_minutes_max': max_total,
                'delivery_time_range': f"{max(5, delivery_time - 5)}-{delivery_time + 10}",
                'total_time_range': f"{min_total}-{max_total}",
                'estimated_delivery_time': (now_value + timedelta(minutes=total_time)).isoformat(),
                'estimated_delivery_time_formatted': (now_value + timedelta(minutes=total_time)).strftime('%I:%M %p, %d %b %Y'),
                'estimated_delivery_time_from': (now_value + timedelta(minutes=min_total)).isoformat(),
                'estimated_delivery_time_to': (now_value + timedelta(minutes=max_total)).isoformat(),
                'estimated_delivery_time_from_formatted': (now_value + timedelta(minutes=min_total)).strftime('%I:%M %p, %d %b %Y'),
                'estimated_delivery_time_to_formatted': (now_value + timedelta(minutes=max_total)).strftime('%I:%M %p, %d %b %Y'),
            }

    def get_business_features(self, obj):
        """
        Fetch feature details from DB for the feature_ids stored in Business.business_features
        and return them in the format: 'FEA01 - Feature_Name'
        """
        feature_ids = obj.business_features or []
        features = BusinessFeature.objects.filter(
            feature_id__in=feature_ids,
            status=True
        ).values_list("feature_id", "details")

        # make a mapping dict {feature_id: details}
        feature_map = dict(features)

        return [
            f"{fid} - {feature_map.get(fid, 'Unknown_Feature')}"
            for fid in feature_ids
        ]

    def get_sub_branches(self, obj):
        # Only include sub-branches for master branches
        if obj.level == 'master' or not obj.master:
            from geopy.distance import geodesic
            
            sub_branches = Business.objects.filter(master=obj.business_id)
            
            # Get user location from context if available
            request = self.context.get('request')
            user_location = None
            
            if request:
                lat = request.query_params.get('lat')
                lng = request.query_params.get('lng')
                
                if lat and lng:
                    try:
                        user_location = (float(lat), float(lng))
                    except (ValueError, TypeError):
                        user_location = None
            
            # Calculate distance for each sub-branch if user location is available
            if user_location:
                sub_branches_with_distance = []
                for sub_branch in sub_branches:
                    try:
                        if sub_branch.latitude and sub_branch.longitude:
                            business_lat = float(sub_branch.latitude)
                            business_lng = float(sub_branch.longitude)
                            business_location = (business_lat, business_lng)
                            distance = geodesic(user_location, business_location).kilometers
                            sub_branch.distance_km = round(distance, 2)
                        else:
                            sub_branch.distance_km = None
                    except (TypeError, ValueError):
                        sub_branch.distance_km = None
                    
                    sub_branches_with_distance.append(sub_branch)
                
                sub_branches = sub_branches_with_distance
            
            return BusinessnearbySerializer(sub_branches, many=True, context=self.context).data
        return []
    
    def to_representation(self, instance):
        """Override to include sub_branches in the response"""
        representation = super().to_representation(instance)
        if instance.level == 'Master Level' or not instance.master:
            representation['sub_branches'] = self.get_sub_branches(instance)
        return representation

class MenuItemsSerializer(serializers.ModelSerializer):
    business_features = serializers.SerializerMethodField()
    item_image = serializers.SerializerMethodField()
    
    class Meta:
        model = MenuItems
        fields = [
            'item_id', 'item_name', 'description', 'item_image',
            'item_category', 'item_type', 'availability_timings', 'preparation_time',
            'quantity', 'original_cost', 'charges', 'selling_price', 'size_label',
            'business_features', 'is_active', 'status', 'created_at', 'updated_at'
        ]
    
    def get_business_features(self, obj):
        """
        Fetch feature details from DB for the feature_ids stored in Business.business_features
        and return them in the format: 'FEA01 - Feature_Name'
        """
        if hasattr(obj, 'business_id') and obj.business_id:
            feature_ids = obj.business_id.business_features or []
            features = BusinessFeature.objects.filter(
                feature_id__in=feature_ids,
                status=True
            ).values_list("feature_id", "details")

            # make a mapping dict {feature_id: details}
            feature_map = dict(features)

            return [
                f"{fid} - {feature_map.get(fid, 'Unknown_Feature')}"
                for fid in feature_ids
            ]
        return []
    
    def get_item_image(self, obj):
        """Build absolute URL for item image"""
        request = self.context.get('request')
        if request and obj.item_image:
            return request.build_absolute_uri(f'/kirazee/{obj.item_image}')
        return None

class productItemsSerializer(serializers.ModelSerializer):
    business_features = serializers.SerializerMethodField()
    item_image = serializers.SerializerMethodField()
    
    class Meta:
        model = productItems
        fields = [
            'item_id', 'item_name', 'item_image', 'item_type', 'material', 'gender', 'color',
            'item_category', 'description', 'is_organic', 'availability_timings', 'weight',
            'size', 'unit', 'rating', 'original_cost', 'gst', 'charges', 'selling_price',
            'wallet_points_availablity', 'wallet_points', 'mfg_data', 'expiry_date', 'stock',
            'business_features', 'is_active', 'status', 'created_at', 'updated_at'
        ]
    
    def get_business_features(self, obj):
        """
        Fetch feature details from DB for the feature_ids stored in Business.business_features
        and return them in the format: 'FEA01 - Feature_Name'
        """
        if hasattr(obj, 'business_id') and obj.business_id:
            feature_ids = obj.business_id.business_features or []
            features = BusinessFeature.objects.filter(
                feature_id__in=feature_ids,
                status=True
            ).values_list("feature_id", "details")

            # make a mapping dict {feature_id: details}
            feature_map = dict(features)

            return [
                f"{fid} - {feature_map.get(fid, 'Unknown_Feature')}"
                for fid in feature_ids
            ]
        return []
    
    def get_item_image(self, obj):
        """Build absolute URL for item image"""
        request = self.context.get('request')
        if request and obj.item_image:
            return request.build_absolute_uri(f'/kirazee/{obj.item_image}')
        return None

class MenuCartSerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuCart
        fields = "__all__"


class OrderSerializer(serializers.ModelSerializer):
    order_number = serializers.UUIDField(read_only=True)
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    user_name = serializers.CharField(source='user_id.name', read_only=True)
    
    class Meta:
        model = Orders
        fields = [
            'order_id', 'order_number', 'user_id', 'business_id', 'business_name', 'user_name',
            'order_type', 'status', 'total_amount', 'discount_amount', 'delivery_charges',
            'final_amount', 'delivery_address_snapshot', 'billing_address_snapshot',
            'delivery_address', 'coupon_code', 'wallet_points_used', 'estimated_delivery_time',
            'actual_delivery_time', 'scheduled_time','delivery_instruction', 'order_instruction', 
            'created_at', 'updated_at'
        ]
        read_only_fields = ['order_id', 'order_number', 'created_at', 'updated_at']


class OrderItemSerializer(serializers.ModelSerializer):
    enhanced_product_details = serializers.SerializerMethodField()
    delivery_instruction = serializers.SerializerMethodField()
    order_instruction = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    product_id = serializers.SerializerMethodField()
    variant_id = serializers.SerializerMethodField()
    
    class Meta:
        model = OrderItems
        fields = [
            'item_id', 'order_id', 'menu_item_id', 'product_item_id', 'product_id', 'variant_id', 'item_name_snapshot',
            'quantity', 'unit_price_snapshot', 'total_price', 'item_details_snapshot',
            'customizations', 'delivery_instruction', 'order_instruction', 
            'created_at', 'enhanced_product_details', 'image_url'
        ]
        read_only_fields = ['item_id', 'created_at']

    def _resolve_fashion_details(self, obj):
        request = self.context.get('request')
        try:
            from django.db import connection
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT fp.product_id, fp.name, fp.description, fp.main_image, uc.category_name,
                           fpv.variant_id, fpv.size, fpv.color
                    FROM fashion_product_variants fpv
                    JOIN fashion_products fp ON fpv.product_id = fp.product_id
                    LEFT JOIN universal_Categories uc ON fp.category_id = uc.category_id
                    WHERE fpv.variant_id = %s
                    LIMIT 1
                    """,
                    [obj.product_item_id],
                )
                row = cursor.fetchone()
                if not row:
                    return None

                product_id, name, description, main_image, category_name, variant_id, size, color = row
                image_url = None
                if main_image and request:
                    rel_path = str(main_image).strip()
                    low = rel_path.lower()
                    if low.startswith('http://') or low.startswith('https://'):
                        image_url = _normalize_media_url(rel_path)
                    else:
                        rel_clean = rel_path.lstrip('/')
                        if rel_clean.startswith('media/'):
                            rel_clean = rel_clean[6:]
                        if rel_clean.lower().startswith('kirazee/'):
                            built = request.build_absolute_uri('/' + rel_clean)
                        else:
                            built = request.build_absolute_uri(f"{settings.MEDIA_URL}{rel_clean}")
                        image_url = _normalize_media_url(built)

                return {
                    'product_id': int(product_id) if product_id is not None else None,
                    'variant_id': int(variant_id) if variant_id is not None else None,
                    'product_name': name,
                    'brand_name': None,
                    'description': description,
                    'image_url': image_url,
                    'category': category_name,
                    'is_organic': None,
                    'rating': None,
                    'size': size,
                    'color': color,
                }
        except Exception:
            return None
    
    def get_enhanced_product_details(self, obj):
        """Get enhanced product details from Groceries_Products table if available"""
        if obj.product_item_id:
            try:
                bt = None
                try:
                    bt = getattr(getattr(obj.order_id, 'business_id', None), 'businessType', None)
                except Exception:
                    bt = None

                if str(bt).upper() == 'R08':
                    details = self._resolve_fashion_details(obj)
                    if details:
                        return details
            except Exception:
                pass

            try:
                from django.db import connection
                with connection.cursor() as cursor:
                    # Resolve groceries product_id when product_item_id stores variant_id
                    # 1) Try variant->product mapping
                    cursor.execute("SELECT product_id FROM Groceries_ProductVariants_1 WHERE variant_id = %s LIMIT 1", [obj.product_item_id])
                    map_row = cursor.fetchone()
                    resolved_product_id = None
                    resolved_variant_id = None
                    if map_row:
                        resolved_product_id = map_row[0]
                        resolved_variant_id = obj.product_item_id
                    else:
                        # 2) Fallback: treat product_item_id as product_id directly (legacy data)
                        cursor.execute("SELECT product_id FROM Groceries_Products WHERE product_id = %s LIMIT 1", [obj.product_item_id])
                        row_pid = cursor.fetchone()
                        if row_pid:
                            resolved_product_id = row_pid[0]

                    if resolved_product_id:
                        cursor.execute("""
                            SELECT 
                                p.product_name,
                                p.brand_name,
                                p.description,
                                p.main_image,
                                p.sub_category,
                                p.is_organic,
                                p.rating
                            FROM Groceries_Products p
                            WHERE p.product_id = %s
                        """, [resolved_product_id])
                        row = cursor.fetchone()
                        if row:
                            request = self.context.get('request')
                            image_url = None
                            if row[3] and request:  # main_image
                                # Build absolute URL safely; do not prepend base if already absolute
                                rel_path = str(row[3]).strip()
                                low = rel_path.lower()
                                if low.startswith('http://') or low.startswith('https://'):
                                    image_url = _normalize_media_url(rel_path)
                                else:
                                    # Clean common prefixes
                                    rel_clean = rel_path.lstrip('/')
                                    if rel_clean.startswith('media/'):
                                        rel_clean = rel_clean[6:]
                                    # If path already starts with kirazee route, use it directly
                                    if rel_clean.lower().startswith('kirazee/'):
                                        built = request.build_absolute_uri('/' + rel_clean)
                                    else:
                                        built = request.build_absolute_uri(f"{settings.MEDIA_URL}{rel_clean}")
                                    image_url = _normalize_media_url(built)
                            # Prefer variant_id from DB mapping; fallback to snapshot if available
                            variant_from_snapshot = None
                            try:
                                if isinstance(obj.item_details_snapshot, dict):
                                    variant_from_snapshot = obj.item_details_snapshot.get('variant_id')
                            except Exception:
                                variant_from_snapshot = None
                            return {
                                'product_id': resolved_product_id,
                                'variant_id': resolved_variant_id if resolved_variant_id is not None else variant_from_snapshot,
                                'product_name': row[0],
                                'brand_name': row[1],
                                'description': row[2],
                                'image_url': image_url,
                                'category': row[4],  # sub_category
                                'is_organic': bool(row[5]),
                                'rating': float(row[6]) if row[6] is not None else None
                            }
            except Exception as e:
                # Log error but don't break the serialization
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Error fetching enhanced product details: {str(e)}")
        
        return None
    
    def get_delivery_instruction(self, obj):
        """Get delivery instruction from the parent order"""
        return obj.order_id.delivery_instruction if obj.order_id else None
    
    def get_order_instruction(self, obj):
        """Get order instruction from the parent order"""
        return obj.order_id.order_instruction if obj.order_id else None

    def get_image_url(self, obj):
        """Build absolute image URL for the order item.
        Priority:
        - If it's a menu item (R02 restaurant), use MenuItems.item_image
        - If it's a product item (R02 products), use productItems.item_image
        - For groceries (R01), the image is available under enhanced_product_details
        """
        request = self.context.get('request')
        if not request:
            return None
        try:
            bt = None
            try:
                bt = getattr(getattr(obj.order_id, 'business_id', None), 'businessType', None)
            except Exception:
                bt = None

            # Menu item image (restaurant menu)
            if obj.menu_item_id:
                try:
                    menu = MenuItems.objects.get(item_id=obj.menu_item_id)
                    if getattr(menu, 'item_image', None):
                        # Prefer FileField.url; fallback to MEDIA_URL + relative path
                        url = getattr(menu.item_image, 'url', None)
                        if url:
                            built = request.build_absolute_uri(url)
                            return _normalize_media_url(built)
                        rel = str(menu.item_image)
                        rel = rel.lstrip('/')
                        if rel.startswith('media/'):
                            rel = rel[6:]
                        built = request.build_absolute_uri(f"{settings.MEDIA_URL}{rel}")
                        return _normalize_media_url(built)
                except MenuItems.DoesNotExist:
                    pass

            # Product item image (restaurant products)
            if obj.product_item_id:
                if str(bt).upper() == 'R08':
                    details = self._resolve_fashion_details(obj)
                    if details and details.get('image_url'):
                        return details.get('image_url')
                    return None

                try:
                    prod = productItems.objects.get(item_id=obj.product_item_id)
                    if getattr(prod, 'item_image', None):
                        url = getattr(prod.item_image, 'url', None)
                        if url:
                            built = request.build_absolute_uri(url)
                            return _normalize_media_url(built)
                        rel = str(prod.item_image)
                        rel = rel.lstrip('/')
                        if rel.startswith('media/'):
                            rel = rel[6:]
                        built = request.build_absolute_uri(f"{settings.MEDIA_URL}{rel}")
                        return _normalize_media_url(built)
                except productItems.DoesNotExist:
                    pass

                # Groceries fallback: resolve product_id and return main_image
                try:
                    pid, _ = self._resolve_grocery_ids(obj)
                    if pid:
                        from django.db import connection
                        with connection.cursor() as cursor:
                            cursor.execute("SELECT main_image FROM Groceries_Products WHERE product_id = %s LIMIT 1", [pid])
                            row = cursor.fetchone()
                            if row and row[0]:
                                rel_path = str(row[0]).strip()
                                low = rel_path.lower()
                                if low.startswith('http://') or low.startswith('https://'):
                                    return _normalize_media_url(rel_path)
                                rel_clean = rel_path.lstrip('/')
                                if rel_clean.startswith('media/'):
                                    rel_clean = rel_clean[6:]
                                if rel_clean.lower().startswith('kirazee/'):
                                    built = request.build_absolute_uri('/' + rel_clean)
                                else:
                                    built = request.build_absolute_uri(f"{settings.MEDIA_URL}{rel_clean}")
                                return _normalize_media_url(built)
                except Exception:
                    pass
        except Exception:
            # Be resilient: never break serialization due to image issues
            return None
        return None

    def _resolve_grocery_ids(self, obj):
        """Helper to resolve groceries product_id and variant_id from product_item_id when needed."""
        if not obj.product_item_id:
            return (None, None)
        try:
            from django.db import connection
            with connection.cursor() as cursor:
                cursor.execute("SELECT product_id FROM Groceries_ProductVariants_1 WHERE variant_id = %s LIMIT 1", [obj.product_item_id])
                row = cursor.fetchone()
                if row:
                    return (row[0], obj.product_item_id)
                cursor.execute("SELECT product_id FROM Groceries_Products WHERE product_id = %s LIMIT 1", [obj.product_item_id])
                row2 = cursor.fetchone()
                if row2:
                    return (row2[0], None)
                # Snapshot fallback when DB mapping doesn't resolve variant/product
                try:
                    if isinstance(obj.item_details_snapshot, dict):
                        pid = obj.item_details_snapshot.get('product_id')
                        vid = obj.item_details_snapshot.get('variant_id')
                        return (pid, vid)
                except Exception:
                    pass
        except Exception:
            pass
        return (None, None)

    def get_product_id(self, obj):
        """Expose canonical product_id for groceries; for non-grocery returns productItems.item_id or None."""
        # If menu item, no product_id
        if obj.menu_item_id:
            return None
        try:
            bt = getattr(getattr(obj.order_id, 'business_id', None), 'businessType', None)
            if str(bt).upper() == 'R08':
                details = self._resolve_fashion_details(obj)
                if details and details.get('product_id') is not None:
                    return int(details.get('product_id'))
                if isinstance(obj.item_details_snapshot, dict) and obj.item_details_snapshot.get('product_id') is not None:
                    return int(obj.item_details_snapshot.get('product_id'))
        except Exception:
            pass
        # Try groceries resolution
        pid, _ = self._resolve_grocery_ids(obj)
        if pid:
            return int(pid)
        # Else fall back to productItems (R02 products)
        try:
            return int(obj.product_item_id) if obj.product_item_id is not None else None
        except Exception:
            return obj.product_item_id

    def get_variant_id(self, obj):
        """Expose variant_id for groceries if available; else None."""
        if obj.menu_item_id:
            return None
        try:
            bt = getattr(getattr(obj.order_id, 'business_id', None), 'businessType', None)
            if str(bt).upper() == 'R08':
                details = self._resolve_fashion_details(obj)
                if details and details.get('variant_id') is not None:
                    return int(details.get('variant_id'))
                if obj.product_item_id is not None:
                    return int(obj.product_item_id)
        except Exception:
            pass
        _, vid = self._resolve_grocery_ids(obj)
        if vid is not None:
            try:
                return int(vid)
            except Exception:
                return vid
        # Final fallback: read from snapshot directly
        try:
            if isinstance(obj.item_details_snapshot, dict) and obj.item_details_snapshot.get('variant_id') is not None:
                return int(obj.item_details_snapshot.get('variant_id'))
        except Exception:
            return obj.item_details_snapshot.get('variant_id') if isinstance(obj.item_details_snapshot, dict) else None
        return None


class OrderDetailSerializer(serializers.ModelSerializer):
    order_number = serializers.UUIDField(read_only=True)
    business_details = serializers.SerializerMethodField()
    user_details = serializers.SerializerMethodField()
    delivery_address_details = serializers.SerializerMethodField()
    available_transitions = serializers.SerializerMethodField()
    total_gst = serializers.SerializerMethodField()
    items_total = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()
    calculated_final_amount = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    
    class Meta:
        model = Orders
        fields = [
            'order_id', 'order_number', 'token_num', 'user_id', 'business_id', 'business_details',
            'user_details', 'order_type', 'status', 'items_total',
            'delivery_charges', 'parcel_charges', 'total_gst', 'subtotal', 'discount_amount',
            'calculated_final_amount', 'final_amount', 'delivery_address_snapshot',
            'billing_address_snapshot', 'delivery_address_details', 'coupon_code',
            'wallet_points_used', 'estimated_delivery_time', 'actual_delivery_time',
            'delivery_instruction', 'order_instruction', 'available_transitions', 
            'payment_status', 'payment_method',
            'created_at', 'updated_at'
        ]
    
    def get_business_details(self, obj):
        if obj.business_id:
            request = self.context.get('request')
            logo_url = None
            banner_url = None
            if request:
                # Business logo
                if getattr(obj.business_id, 'logo', None):
                    logo_attr = obj.business_id.logo
                    logo_path = getattr(logo_attr, 'url', None)
                    if logo_path:
                        logo_url = _normalize_media_url(request.build_absolute_uri(logo_path))
                    else:
                        rel = str(logo_attr)
                        rel = rel.lstrip('/')
                        if not rel.startswith('media/'):
                            rel = f"{rel}"
                        logo_url = _normalize_media_url(request.build_absolute_uri(f"{settings.MEDIA_URL}{rel}"))
                # Business banner
                if getattr(obj.business_id, 'banner', None):
                    banner_attr = obj.business_id.banner
                    banner_path = getattr(banner_attr, 'url', None)
                    if banner_path:
                        banner_url = _normalize_media_url(request.build_absolute_uri(banner_path))
                    else:
                        relb = str(banner_attr)
                        relb = relb.lstrip('/')
                        if not relb.startswith('media/'):
                            relb = f"{relb}"
                        banner_url = _normalize_media_url(request.build_absolute_uri(f"{settings.MEDIA_URL}{relb}"))

            return {
                'business_id': obj.business_id.business_id,
                'business_name': obj.business_id.businessName,
                'business_type': obj.business_id.businessType,
                'address': obj.business_id.address,
                'business_number': obj.business_id.businessNumber,
                'contact_mobile': obj.business_id.contact_mobile,
                'contact_support': obj.business_id.contact_support,
                'logo_url': logo_url,
                'banner_url': banner_url
            }
        return None
    
    def get_user_details(self, obj):
        if obj.user_id:
            return {
                'user_id': obj.user_id.user_id,
                'first_name': obj.user_id.firstName,
                'last_name': obj.user_id.lastName,
                'mobile_number': obj.user_id.mobileNumber,
                'email': obj.user_id.emailID
            }
        return None
    
    def get_delivery_address_details(self, obj):
        if obj.delivery_address_snapshot:
            return obj.delivery_address_snapshot
        elif obj.delivery_address:
            # Access address data from the JSONField
            address_data = obj.delivery_address.address or {}
            return {
                'address_line_1': address_data.get('street', ''),
                'address_line_2': address_data.get('Door no', ''),
                'city': address_data.get('city/town', ''),
                'state': address_data.get('state', ''),
                'pincode': address_data.get('pincode', ''),
                'country': address_data.get('country', ''),
                'latitude': address_data.get('latitude'),
                'longitude': address_data.get('longitude'),
                'address_type': obj.delivery_address.address_type
            }
        return None
    
    def get_available_transitions(self, obj):
        transitions = []
        for transition in obj.get_available_status_transitions():
            transitions.append({
                'action': transition.name,
                'target_status': transition.target,
                'description': transition.name.replace('_', ' ').title()
            })
        return transitions
    
    def get_total_gst(self, obj):
        """Calculate total GST from all order items"""
        from decimal import Decimal
        total_gst = Decimal('0.00')
        
        try:
            # Get all order items for this order
            order_items = obj.items.all()
            
            for item in order_items:
                # Get GST amount from item details snapshot
                if item.item_details_snapshot and isinstance(item.item_details_snapshot, dict):
                    gst_amount = item.item_details_snapshot.get('gst_amount', 0)
                    if gst_amount:
                        # Convert to Decimal and multiply by quantity
                        gst_per_item = round(Decimal(str(gst_amount)))
                        total_gst += gst_per_item * Decimal(str(item.quantity))
        
        except Exception as e:
            # Log error but don't fail the serialization
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error calculating total GST for order {obj.order_id}: {str(e)}")
            total_gst = Decimal('0.00')
        
        return float(total_gst)
    
    def get_items_total(self, obj):
        """Calculate items total: sum(unit_price * quantity)"""
        from decimal import Decimal
        items_total = Decimal('0.00')
        
        try:
            # Get all order items for this order
            order_items = obj.items.all()
            
            for item in order_items:
                # Get unit price from snapshot and multiply by quantity
                unit_price = Decimal(str(item.unit_price_snapshot))
                items_total += unit_price * Decimal(str(item.quantity))
        
        except Exception as e:
            # Log error but don't fail the serialization
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error calculating items total for order {obj.order_id}: {str(e)}")
            items_total = Decimal('0.00')
        
        return float(items_total)
    
    def get_subtotal(self, obj):
        """Calculate subtotal: total_gst + parcel_charges + delivery_charges + items_total"""
        from decimal import Decimal
        
        try:
            total_gst = Decimal(str(self.get_total_gst(obj)))
            items_total = Decimal(str(self.get_items_total(obj)))
            parcel_charges = Decimal(str(obj.parcel_charges))
            delivery_charges = Decimal(str(obj.delivery_charges))
            
            subtotal = total_gst + parcel_charges + delivery_charges + items_total
            return float(subtotal)
        
        except Exception as e:
            # Log error but don't fail the serialization
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error calculating subtotal for order {obj.order_id}: {str(e)}")
            return 0.0
    
    def get_calculated_final_amount(self, obj):
        """Calculate final amount: subtotal - coupon_discount - wallet_points_value"""
        from decimal import Decimal
        
        try:
            subtotal = Decimal(str(self.get_subtotal(obj)))
            coupon_discount = Decimal(str(obj.discount_amount))
            wallet_points_value = Decimal(str(obj.wallet_points_used))
            
            calculated_final_amount = subtotal - coupon_discount - wallet_points_value
            return float(calculated_final_amount)
        
        except Exception as e:
            # Log error but don't fail the serialization
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error calculating final amount for order {obj.order_id}: {str(e)}")
            return 0.0

    def get_payment_status(self, obj):
        try:
            p = Payments.objects.filter(order_id=obj.order_id).order_by('-created_at').first()
            return p.status if p else None
        except Exception:
            return None

    def get_payment_method(self, obj):
        try:
            p = Payments.objects.filter(order_id=obj.order_id).order_by('-created_at').first()
            return p.payment_method if p else None
        except Exception:
            return None


class OrderListSerializer(serializers.ModelSerializer):
    order_number = serializers.UUIDField(read_only=True)
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    logo_url = serializers.SerializerMethodField()
    banner_url = serializers.SerializerMethodField()
    items_count = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    
    class Meta:
        model = Orders
        fields = [
            'order_id', 'order_number', 'token_num', 'business_name', 'logo_url', 'banner_url',
            'order_type', 'status_display', 'final_amount', 'created_at', 'items_count',
            'payment_status', 'payment_method'
        ]
    
    def get_items_count(self, obj):
        """Get the count of items in the order"""
        return obj.items.count() if hasattr(obj, 'items') else 0
    
    def get_logo_url(self, obj):
        """Get business logo URL"""
        request = self.context.get('request')
        if request and obj.business_id and getattr(obj.business_id, 'logo', None):
            return _normalize_media_url(request.build_absolute_uri(obj.business_id.logo.url))
        return None
    
    def get_banner_url(self, obj):
        """Get business banner URL"""
        request = self.context.get('request')
        if request and obj.business_id and getattr(obj.business_id, 'banner', None):
            return _normalize_media_url(request.build_absolute_uri(obj.business_id.banner.url))
        return None

    def get_payment_status(self, obj):
        try:
            p = Payments.objects.filter(order_id=obj.order_id).order_by('-created_at').first()
            return p.status if p else None
        except Exception:
            return None

    def get_payment_method(self, obj):
        try:
            p = Payments.objects.filter(order_id=obj.order_id).order_by('-created_at').first()
            return p.payment_method if p else None
        except Exception:
            return None


class WalletPointsSerializer(serializers.ModelSerializer):
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    rupee_value = serializers.SerializerMethodField()
    
    class Meta:
        model = WalletPoints
        fields = [
            'wallet_id', 'user_id', 'transaction_type', 'transaction_type_display',
            'points', 'balance_after', 'rupee_value', 'related_order', 'related_coupon_purchase',
            'description', 'expires_at', 'is_expired', 'created_at'
        ]
        read_only_fields = ['wallet_id', 'balance_after', 'created_at']
    
    def get_rupee_value(self, obj):
        return float(obj.points * 0.10)  # 10 points = 1 rupee


class CouponSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    discount_display = serializers.SerializerMethodField()
    usage_remaining = serializers.SerializerMethodField()
    
    class Meta:
        model = Coupons
        fields = [
            'coupon_id', 'coupon_code', 'name', 'discount_type', 'discount_value', 'discount_display',
            'created_by', 'business_id', 'business_name', 'valid_from', 'valid_to',
            'is_active', 'max_usage_total', 'max_usage_per_user', 'current_usage_count',
            'usage_remaining', 'points_required', 'created_at', 'updated_at'
        ]
        read_only_fields = ['coupon_id', 'current_usage_count', 'created_at', 'updated_at']
    
    def get_discount_display(self, obj):
        if obj.discount_type == 'percentage':
            return f'{obj.discount_value}% OFF'
        elif obj.discount_type == 'fixed_amount':
            return f'₹{obj.discount_value} OFF'
        elif obj.discount_type == 'free_delivery':
            return 'FREE DELIVERY'
        elif obj.discount_type == 'bogo':
            return 'BUY 1 GET 1'
        return f'{obj.discount_value} OFF'
    
    def get_usage_remaining(self, obj):
        if obj.max_usage_total:
            return max(0, obj.max_usage_total - obj.current_usage_count)
        return None


class CouponRulesSerializer(serializers.ModelSerializer):
    class Meta:
        model = CouponRules
        fields = [
            'rule_id', 'coupon_id', 'rule_type', 'rule_value', 'is_active', 'created_at'
        ]
        read_only_fields = ['rule_id', 'created_at']


class CouponPurchaseSerializer(serializers.ModelSerializer):
    coupon_code = serializers.CharField(source='coupon_id.coupon_code', read_only=True)
    user_name = serializers.CharField(source='user_id.name', read_only=True)
    
    class Meta:
        model = CouponPurchases
        fields = [
            'purchase_id', 'user_id', 'user_name', 'coupon_id', 'coupon_code',
            'points_spent', 'purchased_at'
        ]
        read_only_fields = ['purchase_id', 'purchased_at']


class CouponRedemptionSerializer(serializers.ModelSerializer):
    coupon_code = serializers.CharField(source='coupon_id.coupon_code', read_only=True)
    order_number = serializers.UUIDField(source='order_id.order_number', read_only=True)
    user_name = serializers.CharField(source='user_id.name', read_only=True)
    
    class Meta:
        model = CouponRedemptions
        fields = [
            'redemption_id', 'coupon_id', 'coupon_code', 'order_id', 'order_number',
            'user_id', 'user_name', 'discount_amount_applied', 'original_order_amount',
            'final_order_amount', 'redeemed_at'
        ]
        read_only_fields = ['redemption_id', 'redeemed_at']


class DeliveryChargesSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    
    class Meta:
        model = DeliveryCharges
        fields = [
            'delivery_id', 'business_id', 'business_name', 'base_charge', 'parcel_charges', 'distance_slabs',
            'free_delivery_above', 'max_charge', 'max_delivery_distance', 'peak_hours_start',
            'peak_hours_end', 'peak_hour_multiplier', 'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['delivery_id', 'created_at', 'updated_at']


class PointsConfigurationSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    
    class Meta:
        model = PointsConfiguration
        fields = [
            'config_id', 'business_id', 'business_name', 'points_per_rupee_spent',
            'points_per_rupee_value', 'min_order_value_for_points', 'max_points_per_order',
            'points_expiry_days', 'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['config_id', 'created_at', 'updated_at']


class SearchResultSerializer(serializers.Serializer):
    """Unified search result serializer for businesses, menu items, and product items"""
    result_type = serializers.CharField()  # 'business', 'menu_item', 'product_item'
    id = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField(allow_blank=True, allow_null=True)
    image_url = serializers.CharField(allow_blank=True, allow_null=True)
    business_id = serializers.CharField(allow_null=True)
    business_name = serializers.CharField(allow_blank=True, allow_null=True)
    business_type = serializers.CharField(allow_blank=True, allow_null=True)
    category = serializers.CharField(allow_blank=True, allow_null=True)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
    rating = serializers.FloatField(allow_null=True)
    distance_km = serializers.FloatField(allow_null=True)
    is_available = serializers.BooleanField()
    location = serializers.CharField(allow_blank=True, allow_null=True)
    
    class Meta:
        fields = [
            'result_type', 'id', 'name', 'description', 'image_url', 'business_id',
            'business_name', 'business_type', 'category', 'price', 'rating', 
            'distance_km', 'is_available', 'location'
        ]


class BusinessSearchSerializer(serializers.ModelSerializer):
    """Simplified business serializer for search results"""
    logo_url = serializers.SerializerMethodField()
    distance_km = serializers.SerializerMethodField()
    rating = serializers.SerializerMethodField()
    
    class Meta:
        model = Business
        fields = [
            'business_id', 'businessName', 'businessType', 'businessCategory',
            'description', 'logo_url', 'address', 'city', 'state', 'latitude',
            'longitude', 'distance_km', 'rating', 'businessNumber', 'is_verified'
        ]
    
    def get_logo_url(self, obj):
        request = self.context.get('request')
        if request and obj.logo:
            return request.build_absolute_uri(f'/kirazee/{obj.logo}')
        return None
    
    def get_distance_km(self, obj):
        return getattr(obj, 'distance_km', None)
    
    def get_rating(self, obj):
        return 4.0  # Default rating


class MenuItemSearchSerializer(serializers.ModelSerializer):
    """Simplified menu item serializer for search results"""
    item_image_url = serializers.SerializerMethodField()
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    business_type = serializers.CharField(source='business_id.businessType', read_only=True)
    
    class Meta:
        model = MenuItems
        fields = [
            'item_id', 'item_name', 'description', 'item_image_url', 'item_category',
            'item_type', 'selling_price', 'business_id', 'business_name', 'business_type',
            'is_active', 'status'
        ]
    
    def get_item_image_url(self, obj):
        request = self.context.get('request')
        if request and obj.item_image:
            return request.build_absolute_uri(f'/kirazee/{obj.item_image}')
        return None


class ProductItemSearchSerializer(serializers.ModelSerializer):
    """Simplified product item serializer for search results"""
    item_image_url = serializers.SerializerMethodField()
    business_name = serializers.CharField(source='business_id.businessName', read_only=True)
    business_type = serializers.CharField(source='business_id.businessType', read_only=True)
    
    class Meta:
        model = productItems
        fields = [
            'item_id', 'item_name', 'description', 'item_image_url', 'item_category',
            'item_type', 'selling_price', 'business_id', 'business_name', 'business_type',
            'is_active', 'status', 'stock'
        ]
    
    def get_item_image_url(self, obj):
        request = self.context.get('request')
        if request and obj.item_image:
            return request.build_absolute_uri(f'/kirazee/{obj.item_image}')
        return None
