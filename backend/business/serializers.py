# serializers.py
from pyexpat import model
from datetime import datetime
from django.conf import settings  # Add this import
from rest_framework import serializers
from kirazee_app.models import BusinessFinancial, BusinessType, BusinessFeature, Business, Registration, BusinessMapping
from .models import MenuItems, BOM, productItems, CountryandStates, FashionProduct, FashionProductVariant
from consumer.gro_models import GroceriesCategories
import json
import re

class CountryandStatesSerializer(serializers.ModelSerializer):
    class Meta:
        model = CountryandStates
        fields = ['id', 'country', 'state', 'district', 'taluk', 'pincode', 'status']

class BusinessTypeSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    banner_url = serializers.SerializerMethodField()
    mobile_logo_url = serializers.SerializerMethodField()
    mobile_banner_url = serializers.SerializerMethodField()
    order_types = serializers.SerializerMethodField()
    theme = serializers.SerializerMethodField()  # expose theme JSON
    
    class Meta:
        model = BusinessType
        fields = ['type', 'code', 'categories', 'title', 'svg', 'caption', 'logo_url', 'banner_url', 'mobile_logo_url', 'mobile_banner_url', 'order_types', 'theme']

    def get_logo_url(self, obj):
        return self._build_file_url(getattr(obj, 'logo', None))

    def get_banner_url(self, obj):
        return self._build_file_url(getattr(obj, 'banner', None))

    def get_mobile_logo_url(self, obj):
        return self._build_file_url(getattr(obj, 'mobile_logo', None))

    def get_mobile_banner_url(self, obj):
        return self._build_file_url(getattr(obj, 'mobile_banner', None))

    def _build_file_url(self, value):
        if not value:
            return None

        request = self.context.get('request')

        # If using FileField/ImageField, `value` is a FieldFile and has .url
        if hasattr(value, 'url'):
            url = value.url
        else:
            # If using CharField that stores a path
            url = str(value)
            if not (url.startswith('http://') or url.startswith('https://') or url.startswith('/')):
                url = f"{settings.MEDIA_URL.rstrip('/')}/{url.lstrip('/')}"

        # Make absolute if we can and it’s not already absolute
        if request and not (url.startswith('http://') or url.startswith('https://')):
            return request.build_absolute_uri(url)
        return url

    def get_order_types(self, obj):
        """Return the list of possible order types for this business type.
        If a DB column `order_types` is later added to business_types and mapped on the model,
        prefer that value; otherwise use defaults by code.
        """
        # Prefer DB-provided list if present on the object and is a list
        try:
            db_val = getattr(obj, 'order_types', None)
            if isinstance(db_val, (list, tuple)) and db_val:
                return [str(x).lower().replace('-', '_') for x in db_val]
        except Exception:
            pass

        # Fallback defaults by business type code
        code = (getattr(obj, 'code', None) or '').upper()
        defaults = {
            'R01': ['delivery', 'pickup'],
            'R02': ['delivery', 'dine_in', 'takeaway'],
            # Extend as needed for other codes (R03..R09 etc.)
        }
        return defaults.get(code, ['delivery'])

    def get_theme(self, obj):
        """
        Return theme JSON as-is (dict) or None.
        Example: { "primary_color": "#FF9800", "gradient": "...", "text_color": "#fff" }
        """
        try:
            theme = getattr(obj, 'theme', None)
            # If theme is stored as JSON string accidentally, try to parse
            if isinstance(theme, str):
                import json
                try:
                    return json.loads(theme)
                except Exception:
                    return None
            return theme
        except Exception:
            return None

class BusinessFeatureSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessFeature
        fields = ['feature_id', 'details']

class Businesssection1serializers(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()
    banner_url = serializers.SerializerMethodField()

    class Meta:
        model = Business
        fields = [
            'businessName', 'businessType', 'businessCategory',
            'description', 'business_hours',
            'level', 'master',
            'businessEmail', 'businessNumber', 'businessWhatsapp',
            'logo_url', 'banner_url'
            ]

    def get_logo_url(self, obj):
        request = self.context.get("request")
        if request and obj.logo:
            return request.build_absolute_uri(obj.logo.url)
        return None

    def get_banner_url(self, obj):
        request = self.context.get("request")
        if request and obj.banner:
            return request.build_absolute_uri(obj.banner.url)
        return None

    def create(self, validated_data):
        user_id = self.context.get("user_id")

        try:
            user = Registration.objects.get(user_id=user_id, status=True)
        except:
            raise serializers.ValidationError("Invalid userID")

        # Default level = master if not provided
        level = validated_data.get("level", "master").lower()
        master = validated_data.get("master", None)

        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

        # Master business
        if level == "master":
            business_id = f"KIR{user_id}{timestamp}"
            validated_data["master"] = None

        # Sublevel business
        elif level == "sublevel":
            if not master:
                raise serializers.ValidationError({"master": "Master business_id is required for sublevel"})
            if not Business.objects.filter(business_id=master, level="master").exists():
                raise serializers.ValidationError({"master": "Invalid master business_id"})
            business_id = f"KIR{user_id}{timestamp}"

        else:
            raise serializers.ValidationError({"level": "Invalid level. Must be 'master' or 'sublevel'"})

        validated_data["business_id"] = business_id

        # Pre-fill email/number from user if not mentioned
        if not validated_data.get("businessEmail"):
            validated_data["businessEmail"] = getattr(user, "email", None) or getattr(user, "mobileNumber", None)

        if not validated_data.get("businessNumber"):
            validated_data["businessNumber"] = getattr(user, "mobileNumber", None)

        # Whatsapp default = businessNumber
        if not validated_data.get("businessWhatsapp"):
            validated_data["businessWhatsapp"] = validated_data["businessNumber"]

        # Set status based on business type - R02 should be active by default
        business_type = validated_data.get("businessType", "")
        validated_data["status"] = (business_type == "R02")  # Active for R02, inactive for others

        # Save business
        business = Business.objects.create(**validated_data)

        if level == "master":
            # Only create BusinessMapping if it doesn't exist for this user
            BusinessMapping.objects.get_or_create(
                user=user, 
                defaults={'business': business}
            )

        return business

    def update(self, instance, validated_data):
        # Update business fields
        for field, value in validated_data.items():
            if field not in ['business_id']:  # Don't update business_id
                setattr(instance, field, value)
        
        instance.save()
        return instance

class Businesssection2Serializer(serializers.ModelSerializer):
    class Meta:
        model = Business
        fields = [
            'business_id', 'location', 'address',
            'landmark', 'city',
            'state', 'pincode',
            'contact_support', 'contact_mobile', 'website_url',
            'business_features', 'latitude', 'longitude'
            ]
    
    def update(self, instance, validated_data):
        # Update address & location fields
        instance.location = validated_data.get("location", instance.location)
        instance.address = validated_data.get("address", instance.address)
        instance.landmark = validated_data.get("landmark", instance.landmark)
        instance.city = validated_data.get("city", instance.city)
        instance.state = validated_data.get("state", instance.state)
        instance.pincode = validated_data.get("pincode", instance.pincode)
        instance.contact_support = validated_data.get("contact_support", instance.contact_support)
        instance.contact_mobile = validated_data.get("contact_mobile", instance.contact_mobile)
        instance.website_url = validated_data.get("website_url", instance.website_url)
        instance.business_features = validated_data.get("business_features", instance.business_features)
        instance.latitude = validated_data.get("latitude", instance.latitude)
        instance.longitude = validated_data.get("longitude", instance.longitude)

        instance.save()
        return instance

class Businesssection3Serializer(serializers.ModelSerializer):
    business_id = serializers.CharField(write_only=True)

    class Meta:
        model = BusinessFinancial
        exclude = ['business'] 

    def create(self, validated_data):
        business_id = validated_data.pop("business_id", None)
        
        if not business_id:
            raise serializers.ValidationError({"business_id": "This field is required."})

        try:
            business = Business.objects.get(business_id=business_id)
        except Business.DoesNotExist:
            raise serializers.ValidationError({"business_id": "Invalid business_id"})

        # Set default Razorpay credentials from settings if not provided
        if not validated_data.get('razor_pay_key_id'):
            validated_data['razor_pay_key_id'] = getattr(settings, 'RAZORPAY_KEY_ID', '')
        
        if not validated_data.get('razor_pay_key_code'):
            validated_data['razor_pay_key_code'] = getattr(settings, 'RAZORPAY_KEY_SECRET', '')
        
        if not validated_data.get('razor_webhook_secret'):
            validated_data['razor_webhook_secret'] = getattr(settings, 'RAZORPAY_WEBHOOK_SECRET', '')

        try:
            # Add business instance to validated data
            validated_data['business'] = business
            
            # Create new financial record
            financial = BusinessFinancial.objects.create(**validated_data)
            return financial
            
        except Exception as e:
            raise serializers.ValidationError({"error": str(e)})

class MenuItemsSerializer(serializers.ModelSerializer):
    item_image_url = serializers.SerializerMethodField()
    gst_percentage = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, source='gst')
    sku = serializers.CharField(max_length=255, required=False, allow_blank=True, allow_null=True)
    size_label = serializers.CharField(max_length=225, required=False, allow_blank=True)
    
    class Meta:
        model = MenuItems
        fields = [
            'item_id', 'item_name', 'sku', 'description',
            'item_image', 'item_image_url',  # Add item_image_url to fields
            'item_category', 'item_type', 'availability_timings', 'preparation_time',
            'quantity', 'original_cost', 'gst', 'gst_percentage', 'charges', 'selling_price', 'size_label',
            'is_active', 'status', 'created_at', 'updated_at'
        ]
        read_only_fields = ['item_id', 'charges', 'created_at', 'updated_at']

    def _normalize_item_image_db_path(self, instance):
        """Ensure the database stores the image path with 'media/' prefix"""
        if instance.item_image and instance.item_image.name:
            current_path = instance.item_image.name
            # If path doesn't start with 'media/', add it
            if not current_path.startswith('media/'):
                # Normalize folder name: menuitems -> menuItems
                if current_path.startswith('menuitems/'):
                    current_path = 'menuItems/' + current_path[len('menuitems/'):]
                elif not current_path.startswith('menuItems/'):
                    current_path = f'menuItems/{current_path}' if '/' not in current_path else current_path
                
                # Add media/ prefix
                new_path = f'media/{current_path}'
                
                # Update the database field directly
                from django.db import connection
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE menuItems SET item_image = %s WHERE item_id = %s",
                        [new_path, instance.item_id]
                    )
                # Refresh the instance
                instance.refresh_from_db()

    def get_item_image_url(self, obj):
        request = self.context.get('request')
        if not request or not obj.item_image:
            return None
        
        # Try to get URL from ImageField.url first (Django's storage handles the path)
        url = getattr(obj.item_image, 'url', '') or ''
        if url:
            # If it's already a full URL, return as is
            if url.startswith('http://') or url.startswith('https://'):
                return url
            # If it's a relative path starting with /, check for duplicate media/
            if url.startswith('/'):
                # Remove duplicate media/ if present (e.g., /kirazee/media/media/menuitems/...)
                clean_url = url.replace('/media/media/', '/media/')
                return request.build_absolute_uri(clean_url)
            # For relative paths without leading /, prepend MEDIA_URL
            clean_url = url.lstrip('/')
            if clean_url.startswith('media/'):
                clean_url = clean_url[len('media/'):]
            return request.build_absolute_uri(settings.MEDIA_URL + clean_url)
        
        # Fallback to using name attribute
        name = getattr(obj.item_image, 'name', '') or ''
        if not name:
            return None
        
        name = name.lstrip('/')
        # Remove any kirazee/ prefix
        if name.startswith('kirazee/'):
            name = name[len('kirazee/'):]
        # Remove media/ if present (MEDIA_URL already includes it)
        if name.startswith('media/'):
            name = name[len('media/'):]
        # Collapse duplicated prefixes and fix legacy nested folder names
        # Handle both menuItems (capital I) and menuitems (lowercase) for compatibility
        if name.startswith('menuitems/menuitems/'):
            name = name[len('menuitems/'):]
        if name.startswith('menuItems/menuItems/'):
            name = name[len('menuItems/'):]
        if name.startswith('menuitems/images/') or name.startswith('menuItems/images/'):
            # Remove the menuitems/menuItems prefix, keep images/
            if name.startswith('menuitems/'):
                name = name[len('menuitems/'):]
            elif name.startswith('menuItems/'):
                name = name[len('menuItems/'):]
        # Handle legacy images/ folder directly (not under menuitems/)
        if name.startswith('images/'):
            # Keep images/ folder as is - it's a valid legacy path
            pass
        # Normalize folder name to menuItems (capital I) to match existing folder
        elif name.startswith('menuitems/') and not name.startswith('menuItems/'):
            name = 'menuItems/' + name[len('menuitems/'):]
        # If name doesn't include a folder, default to menuItems/ (matching folder name)
        elif name and '/' not in name:
            name = f'menuItems/{name}'
        
        # Build URL using MEDIA_URL (which is "/kirazee/media/")
        # Handle URL encoding to prevent double encoding
        final_url = settings.MEDIA_URL + name
        # Decode if double-encoded, then re-encode properly
        try:
            # If the name contains encoded characters, decode once to avoid double encoding
            decoded_name = name
            if '%' in name:
                # Try to decode once (in case it's already encoded)
                import urllib.parse
                try:
                    decoded_name = urllib.parse.unquote(name)
                except:
                    pass
            final_url = settings.MEDIA_URL + decoded_name
        except:
            pass
        
        return request.build_absolute_uri(final_url)

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        url = self.get_item_image_url(instance)
        rep['item_image'] = url
        rep['item_image_url'] = url
        # Ensure gst is included in response (for backward compatibility)
        if hasattr(instance, 'gst') and instance.gst is not None:
            rep['gst'] = float(instance.gst)
        return rep

    def validate_item_image(self, value):
        # When updating, the frontend might send back the image URL as a string.
        # An actual file upload will be an UploadedFile object.
        # If it's a string, it means no new file was uploaded, so we skip validation.
        if isinstance(value, str):
            # This special exception tells DRF to skip validation for this field
            # and use the existing value from the model instance.
            raise serializers.SkipField()
        return value
    
    def validate_is_active(self, value):
        """Convert string boolean values to actual boolean"""
        if isinstance(value, str):
            if value.lower() in ('true', '1', 'yes'):
                return True
            elif value.lower() in ('false', '0', 'no'):
                return False
        return bool(value)
    
    def validate_status(self, value):
        if isinstance(value, str):
            if value.lower() in ('true', '1', 'yes'):
                return True
            elif value.lower() in ('false', '0', 'no'):
                return False
        return bool(value)
    
    def validate_selling_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Selling price must be greater than 0")
        return value
    
    def validate_availability_timings(self, value):
        if not value:
            return value
        
        # If it's a string, try to parse it as JSON
        if isinstance(value, str):
            try:
                import json
                value = json.loads(value)
            except json.JSONDecodeError:
                raise serializers.ValidationError("Availability timings must be valid JSON")
        
        # Validate JSON structure
        if not isinstance(value, dict):
            raise serializers.ValidationError("Availability timings must be a JSON object")
        
        valid_days = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
        
        for day, timings in value.items():
            if day not in valid_days:
                raise serializers.ValidationError(f"Invalid day: {day}. Must be one of {valid_days}")
            
            if not isinstance(timings, list):
                raise serializers.ValidationError(f"Timings for {day} must be a list")
            
            for timing in timings:
                if not isinstance(timing, dict):
                    raise serializers.ValidationError(f"Each timing entry for {day} must be an object")
                
                if 'open' not in timing or 'close' not in timing:
                    raise serializers.ValidationError(f"Each timing entry must have 'open' and 'close' fields")
                
                # Validate time format (HH:MM)
                import re
                time_pattern = r'^([0-1]?[0-9]|2[0-3]):[0-5][0-9]$'
                if not re.match(time_pattern, timing['open']) or not re.match(time_pattern, timing['close']):
                    raise serializers.ValidationError("Time format must be HH:MM (24-hour format)")
        
        return value
    
    def create(self, validated_data):
        # Calculate GST charges before saving
        if validated_data.get('original_cost') and validated_data.get('gst'):
            validated_data['charges'] = (validated_data['original_cost'] * validated_data['gst']) / 100
        
        # Ensure size_label always has a sensible default
        if not validated_data.get('size_label'):
            validated_data['size_label'] = 'Regular'

        # Force is_active and status to True (1) when creating new menu items
        validated_data['is_active'] = True
        validated_data['status'] = True
        
        # Pre-generate item_id before creating instance to ensure it's available during file upload
        # This prevents issues where upload_to function is called before item_id is set
        if 'item_id' not in validated_data or not validated_data.get('item_id'):
            last_item = MenuItems.objects.order_by('-item_id').first()
            if last_item:
                validated_data['item_id'] = last_item.item_id + 1
            else:
                validated_data['item_id'] = 182250
        
        obj = super().create(validated_data)
        self._normalize_item_image_db_path(obj)
        return obj
    
    def update(self, instance, validated_data):
        # Recalculate GST charges if original_cost or gst is updated
        if 'original_cost' in validated_data or 'gst' in validated_data:
            original_cost = validated_data.get('original_cost', instance.original_cost)
            gst = validated_data.get('gst', instance.gst)
            if original_cost and gst:
                validated_data['charges'] = (original_cost * gst) / 100
        
        # Get business type to determine sync behavior
        business_type = None
        try:
            if hasattr(instance, 'business_id') and instance.business_id:
                business_type = instance.business_id.businessType
        except Exception:
            pass
        
        # R01 (Grocery): When status changes, sync is_active with status
        # R02 (Restaurant): When status changes, only change status (not is_active)
        if business_type == 'R01':
            # For R01: Sync is_active with status
            if 'status' in validated_data:
                validated_data['is_active'] = bool(validated_data['status'])
            elif 'is_active' in validated_data:
                validated_data['status'] = bool(validated_data['is_active'])
        else:
            # For R02 or other business types: Only sync if explicitly provided
            # If status is provided but is_active is not, don't auto-sync
            # If is_active is provided but status is not, don't auto-sync
            pass
        
        obj = super().update(instance, validated_data)
        self._normalize_item_image_db_path(obj)
        return obj


class FashionProductVariantSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = FashionProductVariant
        fields = [
            'variant_id', 'product', 'business_id', 'sku', 'barcode',
            'selling_price', 'mrp', 'stock_qty',
            'net_weight', 'net_weight_unit', 'original_cost', 'charges',
            'stock', 'mfg_date', 'expiry_date',
            'size', 'color', 'material', 'gender', 'attributes',
            'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['variant_id', 'created_at', 'updated_at']


class FashionProductSerializer(serializers.ModelSerializer):
    def _build_image_url(self, request, value):
        if not value:
            return None
        url = str(value).strip()
        if not url:
            return None
        if url.startswith('http://') or url.startswith('https://'):
            return url

        if url.startswith('/'):
            clean_url = url.replace('/media/media/', '/media/')
            return request.build_absolute_uri(clean_url) if request else clean_url

        clean = url.lstrip('/')
        if clean.startswith('kirazee/'):
            clean = clean[len('kirazee/'):]
        if clean.startswith('media/'):
            clean = clean[len('media/'):]

        rel = settings.MEDIA_URL + clean
        return request.build_absolute_uri(rel) if request else rel

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        request = self.context.get('request')

        for f in ['main_image', 'image2', 'image3', 'image4']:
            rep[f] = self._build_image_url(request, rep.get(f))
        return rep

    class Meta:
        model = FashionProduct
        fields = [
            'product_id', 'variant_id', 'business_id', 'category', 'subcategory',
            'name', 'description', 'brand',
            'base_price', 'gst_rate_default', 'hsn_code',
            'main_image', 'image2', 'image3', 'image4',
            'rating', 'item_placed_at',
            'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['product_id', 'variant_id', 'created_at', 'updated_at']
        extra_kwargs = {
            'category': {'allow_null': True, 'required': False},
            'subcategory': {'allow_null': True, 'required': False},
        }

    def validate_category(self, value):
        # Allow integer category_id from category_mapping without FK validation
        if value is None:
            return value
        # When using a FK field, DRF typically converts the incoming PK to a model instance
        if hasattr(value, 'category_id'):
            return value
        if isinstance(value, int):
            return value
        try:
            return int(value)
        except (ValueError, TypeError):
            raise serializers.ValidationError("Category must be an integer ID from category_mapping.")

    def validate_subcategory(self, value):
        # Allow string subcategory name without FK validation
        if value is None:
            return value
        if isinstance(value, str):
            return value.strip()
        raise serializers.ValidationError("Subcategory must be a string name.")


class FashionProductWithVariantsSerializer(FashionProductSerializer):
    variants = FashionProductVariantSerializer(many=True, read_only=True)

    class Meta(FashionProductSerializer.Meta):
        fields = FashionProductSerializer.Meta.fields + ['variants']


class BOMSerializer(serializers.ModelSerializer):
    class Meta:
        model = BOM
        fields = ['bom_id', 'business_id', 'product_id', 'ingredients', 'quantity', 'unit', 'cost', 'status', 'created_at', 'updated_at']
        read_only_fields = ['bom_id', 'business_id', 'product_id', 'created_at', 'updated_at']

    def validate_cost(self, value):
        """Validate that cost is positive"""
        if value <= 0:
            raise serializers.ValidationError("Cost must be greater than 0")
        return value

    def validate_quantity(self, value):
        """Validate that quantity is positive"""
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than 0")
        return value

    def validate_ingredients(self, value):
        """Validate that ingredients is not empty"""
        if not value or not value.strip():
            raise serializers.ValidationError("Ingredients cannot be empty")
        return value.strip()

    def validate_unit(self, value):
        """Validate that unit is not empty"""
        if not value or not value.strip():
            raise serializers.ValidationError("Unit cannot be empty")
        return value.strip()


class GroceriesCategorySerializer(serializers.ModelSerializer):
    business_id = serializers.CharField(write_only=True)
    business_name = serializers.CharField(source='business.businessName', read_only=True)
    # Accept parent category as a NAME string from the client.
    # We map it directly into the parent_category field (db_column='parent_category_id')
    parent_category_id = serializers.CharField(write_only=True, required=False, allow_blank=True, allow_null=True)
    parent_category_name = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = GroceriesCategories
        fields = [
            'category_id', 'business_id', 'business_name',
            'category_name', 'parent_category', 'parent_category_id', 'parent_category_name', 'gst_rate',
            'category_image', 'created_at', 'updated_at'
        ]
        read_only_fields = ['category_id', 'created_at', 'updated_at']

    def create(self, validated_data):
        business_id = validated_data.pop('business_id', None)
        parent_category_id = validated_data.pop('parent_category_id', None)
        parent_category_name = validated_data.pop('parent_category_name', None)

        if not business_id:
            raise serializers.ValidationError({'business_id': 'This field is required.'})

        try:
            business = Business.objects.get(business_id=business_id)
        except Business.DoesNotExist:
            raise serializers.ValidationError({'business_id': 'Invalid business_id'})

        validated_data['business'] = business

        # Determine parent category NAME (string) from the incoming fields, if any.
        parent_name = None
        if parent_category_id:
            parent_name = str(parent_category_id).strip() or None
        if not parent_name and parent_category_name:
            parent_name = str(parent_category_name).strip() or None

        if parent_name:
            # Store the name directly in the parent_category field (VARCHAR column parent_category_id)
            validated_data['parent_category'] = parent_name

        return super().create(validated_data)

    def update(self, instance, validated_data):
        business_id = validated_data.pop('business_id', None)
        parent_category_id = validated_data.pop('parent_category_id', None)
        parent_category_name = validated_data.pop('parent_category_name', None)

        if business_id is not None:
            try:
                business = Business.objects.get(business_id=business_id)
            except Business.DoesNotExist:
                raise serializers.ValidationError({'business_id': 'Invalid business_id'})
            validated_data['business'] = business
        else:
            business = instance.business

        # Determine parent category NAME (string) from incoming fields.
        parent_name = None
        if parent_category_id is not None:
            parent_name = str(parent_category_id).strip() or None
        if not parent_name and parent_category_name:
            parent_name = str(parent_category_name).strip() or None

        # If explicitly provided as empty string or null, clear the parent
        if parent_category_id == "" or parent_category_id is None and parent_category_name == "":
            validated_data['parent_category'] = None
        elif parent_name:
            validated_data['parent_category'] = parent_name

        return super().update(instance, validated_data)


class productItemsSerializer(serializers.ModelSerializer):
    import json
    import re
    from datetime import datetime
    from rest_framework import serializers
    from .models import productItems
    
    item_image_url = serializers.SerializerMethodField()

    class Meta:
        model = productItems
        fields = [
            'item_id', 'business_id', 'item_name', 'item_image', 'item_image_url',
            'item_type', 'material', 'gender', 'color',
            'item_category', 'description', 'item_placed_at', 'is_organic',
            'availability_timings', 'weight', 'size', 'unit',
            'rating', 'original_cost', 'gst', 'charges',
            'selling_price', 'wallet_points_availablity',
            'wallet_points', 'mfg_data', 'expiry_date',
            'stock', 'is_active', 'status', 'created_at', 'updated_at'
        ]
        read_only_fields = ['item_id', 'business_id', 'created_at', 'updated_at']
    
    def _normalize_item_image_db_path(self, instance):
        """Ensure the database stores the image path with 'media/' prefix"""
        if instance.item_image and instance.item_image.name:
            current_path = instance.item_image.name
            # If path doesn't start with 'media/', add it
            if not current_path.startswith('media/'):
                # Check business type to determine correct folder
                try:
                    business_type = instance.business_id.businessType if instance.business_id else None
                    if business_type == 'R01':  # Grocery business
                        if not current_path.startswith('grocery/'):
                            current_path = f'grocery/{current_path}' if '/' not in current_path else current_path
                    else:
                        # Default productItems folder for other business types
                        if not current_path.startswith('productItems/'):
                            current_path = f'productItems/{current_path}' if '/' not in current_path else current_path
                except Exception:
                    # Fallback to productItems folder
                    if not current_path.startswith('productItems/'):
                        current_path = f'productItems/{current_path}' if '/' not in current_path else current_path
                
                # Add media/ prefix
                new_path = f'media/{current_path}'
                
                # Update the database field directly
                from django.db import connection
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE productItems SET item_image = %s WHERE item_id = %s",
                        [new_path, instance.item_id]
                    )
                # Refresh the instance
                instance.refresh_from_db()
    
    def get_item_image_url(self, obj):
        request = self.context.get('request')
        if not request or not obj.item_image:
            return None
        
        # Try to get URL from ImageField.url first (Django's storage handles the path)
        url = getattr(obj.item_image, 'url', '') or ''
        if url:
            # If it's already a full URL, return as is
            if url.startswith('http://') or url.startswith('https://'):
                return url
            # If it's a relative path starting with /, check for duplicate media/
            if url.startswith('/'):
                # Remove duplicate media/ if present (e.g., /kirazee/media/media/productItems/...)
                clean_url = url.replace('/media/media/', '/media/')
                return request.build_absolute_uri(clean_url)
            # For relative paths without leading /, prepend MEDIA_URL
            clean_url = url.lstrip('/')
            if clean_url.startswith('media/'):
                clean_url = clean_url[len('media/'):]
            return request.build_absolute_uri(settings.MEDIA_URL + clean_url)
        
        # Fallback to using name attribute
        name = getattr(obj.item_image, 'name', '') or ''
        if not name:
            return None
        
        name = name.lstrip('/')
        # Remove media/ if present (MEDIA_URL already includes it)
        if name.startswith('media/'):
            name = name[len('media/'):]
        
        # Check business type to determine correct folder structure
        try:
            business_type = obj.business_id.businessType if obj.business_id else None
            if business_type == 'R01':  # Grocery business
                if not name.startswith('grocery/') and name:
                    name = f'grocery/{name}'
            else:
                # Default productItems folder for other business types
                if not name.startswith('productItems/') and name:
                    name = f'productItems/{name}'
        except Exception:
            # Fallback to productItems folder
            if not name.startswith('productItems/') and name:
                name = f'productItems/{name}'
        
        # Build URL using MEDIA_URL (which is "/kirazee/media/")
        return request.build_absolute_uri(settings.MEDIA_URL + name)
    
    def to_representation(self, instance):
        rep = super().to_representation(instance)
        url = self.get_item_image_url(instance)
        rep['item_image'] = url
        rep['item_image_url'] = url
        return rep
    
    def validate_selling_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Selling price must be greater than 0")
        return value
    
    def validate_wallet_points_availablity(self, value):
        if value in [0, 1]:
            return bool(value)
        return value
    
    def validate_is_active(self, value):
        if isinstance(value, str):
            if value.lower() in ('true', '1', 'yes'):
                return True
            elif value.lower() in ('false', '0', 'no'):
                return False
        return bool(value)
    
    def validate_status(self, value):
        if isinstance(value, str):
            if value.lower() in ('true', '1', 'yes'):
                return True
            elif value.lower() in ('false', '0', 'no'):
                return False
        return bool(value)
    
    def validate_mfg_data(self, value):
        if value and value > datetime.now().date():
            raise serializers.ValidationError("Manufacturing date cannot be in the future")
        return value
        
    def validate_expiry_date(self, value):
        if value and 'mfg_data' in self.initial_data:
            if value <= datetime.strptime(self.initial_data['mfg_data'], '%Y-%m-%d').date():
                raise serializers.ValidationError("Expiry date must be after manufacturing date")
        return value
    
    def validate_availability_timings(self, value):
        if not value:
            return value
            
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                raise serializers.ValidationError("Availability timings must be valid JSON")
        
        if not isinstance(value, dict):
            raise serializers.ValidationError("Availability timings must be a JSON object")
        
        valid_days = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
        
        for day, timings in value.items():
            if day not in valid_days:
                raise serializers.ValidationError(f"Invalid day: {day}. Must be one of {valid_days}")
            
            if not isinstance(timings, list):
                raise serializers.ValidationError(f"Timings for {day} must be a list")
            
            for timing in timings:
                if not isinstance(timing, dict):
                    raise serializers.ValidationError(f"Each timing entry for {day} must be an object")
                
                if 'open' not in timing or 'close' not in timing:
                    raise serializers.ValidationError(f"Each timing entry must have 'open' and 'close' fields")
                
                time_pattern = r'^([0-1]?[0-9]|2[0-3]):[0-5][0-9]$'
                if not re.match(time_pattern, timing['open']) or not re.match(time_pattern, timing['close']):
                    raise serializers.ValidationError("Time format must be HH:MM (24-hour format)")
        
        return value
    
    def create(self, validated_data):
        if validated_data.get('original_cost') and validated_data.get('gst'):
            validated_data['charges'] = (validated_data['original_cost'] * validated_data['gst']) / 100
        
        # Force is_active and status to True (1) when creating new product items
        validated_data['is_active'] = True
        validated_data['status'] = True
        
        # Set other default values if not provided
        validated_data.setdefault('wallet_points_availablity', False)
        validated_data.setdefault('wallet_points', 0)
        validated_data.setdefault('stock', 0)
        
        obj = super().create(validated_data)
        self._normalize_item_image_db_path(obj)
        return obj
    
    def update(self, instance, validated_data):
        if 'original_cost' in validated_data or 'gst' in validated_data:
            original_cost = validated_data.get('original_cost', instance.original_cost)
            gst = validated_data.get('gst', instance.gst)
            if original_cost and gst:
                validated_data['charges'] = (original_cost * gst) / 100
        
        # Get business type to determine sync behavior
        business_type = None
        try:
            if hasattr(instance, 'business_id') and instance.business_id:
                business_type = instance.business_id.businessType
        except Exception:
            pass
        
        # R01 (Grocery): When status changes, sync is_active with status
        # R02 (Restaurant): When status changes, only change status (not is_active)
        if business_type == 'R01':
            # For R01: Sync is_active with status
            if 'status' in validated_data:
                validated_data['is_active'] = bool(validated_data['status'])
            elif 'is_active' in validated_data:
                validated_data['status'] = bool(validated_data['is_active'])
        else:
            # For R02 or other business types: Only change status, not is_active
            # If status is provided but is_active is not, don't auto-sync
            # If is_active is provided but status is not, don't auto-sync
            pass
        
        # Handle date fields
        if 'mfg_data' in validated_data and 'expiry_date' not in validated_data:
            if validated_data['mfg_data'] and instance.expiry_date:
                if instance.expiry_date <= validated_data['mfg_data']:
                    raise serializers.ValidationError(
                        {"expiry_date": "Must be after manufacturing date"}
                    )
        
        obj = super().update(instance, validated_data)
        
        # Normalize image path if image was updated
        if 'item_image' in validated_data:
            self._normalize_item_image_db_path(obj)
        
        return obj

class BusinessFinancialDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessFinancial
        fields = [
            'id', 'owner_pan', 'gstin', 'ifsc_code', 
            'account_number', 'razor_pay_key_id', 
            'razor_pay_key_code', 'razor_webhook_secret',
            'fssai_certification_number', 'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

# =============================
# Counter POS Serializers
# =============================
try:
    from .models import BusinessCounterOrders, BusinessCounterItems, BusinessCounterLogs
except Exception:
    BusinessCounterOrders = None
    BusinessCounterItems = None
    BusinessCounterLogs = None

if BusinessCounterItems:
    class BusinessCounterItemsSerializer(serializers.ModelSerializer):
        menu_item_id = serializers.PrimaryKeyRelatedField(
            queryset=MenuItems.objects.all(),
            required=False,
            allow_null=True
        )
        class Meta:
            model = BusinessCounterItems
            fields = [
                'id', 'order_id', 'business_id', 'menu_item_id', 'product_id', 
                'variant_id', 'sku', 'item_name', 'size_label', 'quantity', 'unit_price', 
                'gst', 'line_total', 'is_customized', 'customization_details', 
                'notes', 'created_at', 'updated_at'
            ]
            read_only_fields = ['id', 'order_id', 'business_id', 'line_total', 'created_at', 'updated_at']
        def validate(self, data):
            menu_item_id = data.get('menu_item_id')
            product_id = data.get('product_id')
            variant_id = data.get('variant_id')
            # Allow menu_item_id, product_id, or variant_id (variant_id implies product_id exists)
            if not menu_item_id and not product_id and not variant_id:
                raise serializers.ValidationError(
                    "Either menu_item_id (for restaurant items), product_id (for grocery products), or variant_id (for grocery variants) must be provided"
                )
            return data
        def validate_quantity(self, value):
            if value <= 0:
                raise serializers.ValidationError("Quantity must be greater than 0")
            return value
        def validate_unit_price(self, value):
            if value < 0:
                raise serializers.ValidationError("Unit price cannot be negative")
            return value


if BusinessCounterOrders and BusinessCounterItems:
    class BusinessCounterOrdersSerializer(serializers.ModelSerializer):
        items = BusinessCounterItemsSerializer(many=True, read_only=False, required=False)
        
        class Meta:
            model = BusinessCounterOrders
            fields = [
                'order_id', 'business_id', 'user_id', 'username', 'customer_mobile', 'customer_email', 'token_number', 'offline_token_no', 
                'order_type', 'service_mode', 'payment_method', 'subtotal', 'gst_total', 
                'total_amount', 'discount_amount', 'discount_percentage', 'discount_type', 'discount_reason',
                'paid_amount', 'remaining_amount', 'status', 'remarks', 'email_sent', 'delivery_charges','items', 'created_at', 'updated_at',
                'cancellation_reason', 'cancelled_at'
            ]
            read_only_fields = ['order_id', 'token_number', 'email_sent', 'created_at', 'updated_at']
        
        def validate_customer_mobile(self, value):
            """Allow blank values for customer_mobile"""
            if value is None or value == '':
                return 'skipped'
            return value
        
        def validate_customer_email(self, value):
            """Allow blank values for customer_email"""
            if value is None or value == '':
                return 'skipped'
            return value
        
        def validate_payment_method(self, value):
            allowed_methods = ['cash', 'card', 'upi', 'online', 'wallet']
            if value and value.lower() not in allowed_methods:
                raise serializers.ValidationError(
                    f"Payment method must be one of: {', '.join(allowed_methods)}"
                )
            return value.lower() if value else value
        def validate_order_type(self, value):
            allowed_types = ['menu', 'grocery', 'mixed']
            if value and value.lower() not in allowed_types:
                raise serializers.ValidationError(
                    f"Order type must be one of: {', '.join(allowed_types)}"
                )
            return value.lower() if value else value
        def validate_service_mode(self, value):
            allowed_modes = ['dine_in', 'takeaway', 'pickup', 'delivery']
            if value:
                normalized = value.lower().replace('-', '_').strip()
                # Normalize common aliases
                if normalized == 'pick_up':
                    normalized = 'pickup'
                if normalized not in allowed_modes:
                    raise serializers.ValidationError(
                        f"Service mode must be one of: {', '.join(allowed_modes)}"
                    )
                return normalized
            return value
        def validate(self, data):
            if data.get('subtotal', 0) < 0:
                raise serializers.ValidationError({"subtotal": "Subtotal cannot be negative"})
            if data.get('total_amount', 0) < 0:
                raise serializers.ValidationError({"total_amount": "Total amount cannot be negative"})
            return data
        def create(self, validated_data):
            items_data = validated_data.pop('items', [])
            order = BusinessCounterOrders.objects.create(**validated_data)
            for item_data in items_data:
                item_data['order_id'] = order
                item_data['business_id'] = order.business_id
                BusinessCounterItems.objects.create(**item_data)
            return order
        def update(self, instance, validated_data):
            items_data = validated_data.pop('items', None)
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            if items_data is not None:
                instance.items.all().delete()
                for item_data in items_data:
                    item_data['order_id'] = instance
                    item_data['business_id'] = instance.business_id
                    BusinessCounterItems.objects.create(**item_data)
            return instance


if BusinessCounterLogs:
    class BusinessCounterLogsSerializer(serializers.ModelSerializer):
        class Meta:
            model = BusinessCounterLogs
            fields = [
                'log_id', 'business_id', 'user_id', 'action_type', 
                'reference_id', 'old_data', 'new_data', 'description', 
                'ip_address', 'user_agent', 'created_at'
            ]
            read_only_fields = ['log_id', 'created_at']
        def validate_action_type(self, value):
            if not value or not value.strip():
                raise serializers.ValidationError("Action type cannot be empty")
            return value.strip()
