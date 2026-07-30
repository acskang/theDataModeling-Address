# Region(법정동/행정동)은 아래 LegalRegion/AdministrativeRegion/RegionMapping으로 구현되었다.
# 설계 근거: doc/data-model/region-design-proposal.md
# Road(도로명)는 아래 RoadName/RoadSegment로 구현되었다.
# 설계 근거: doc/data-model/road-design-proposal.md
# Address(도로명주소)는 아래 Address/AddressJibun/AddressAdditionalInfo로 구현되었다.
# 설계 근거: doc/data-model/address-design-proposal-v2.md (address-design-proposal.md는 폐기됨)
# Building(건물)은 아래 Building으로 구현되었다. Address와는 하드 FK가 아니라
# 소프트 링크(matching_addresses() 참고).
# 설계 근거: doc/data-model/building-design-proposal.md
# BuildingUnit(동/호)은 별도 모델을 두지 않는다 - 건물관리번호(Building)가 이미
# 동 단위 식별자로 기능하고, 층/호/호접미사는 DetailAddress가 커버해 3단 구조가
# 필요 없다는 것이 이번 설계의 판단이다.
# 판단 근거: doc/data-model/detail-address-design-proposal.md §4
# DetailAddress(상세주소)는 아래 DetailAddress로 구현되었다. Building.building_mgmt_no가
# 이미 unique=True라 building은 하드 FK다("상세주소 동 표시"는 별도 모델 없이
# floor_seq_no/ho_seq_no/ho_suffix_seq_no가 모두 0인 행으로 통합 표현).
# 설계 근거: doc/data-model/detail-address-design-proposal.md

from django.db import models


class RegionLevel(models.TextChoices):
    SIDO = 'SIDO', '시/도'
    SIGUNGU = 'SIGUNGU', '시/군/구'
    EMD = 'EMD', '읍/면/동'
    RI = 'RI', '리'


class AbstractRegion(models.Model):
    code = models.CharField('코드', max_length=10, unique=True)
    name = models.CharField('명칭', max_length=100)
    level = models.CharField('레벨', max_length=10, choices=RegionLevel.choices)
    is_active = models.BooleanField('유효 여부', default=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        abstract = True

    def __str__(self):
        return f'[{self.get_level_display()}] {self.name} ({self.code})'


class LegalRegion(AbstractRegion):
    """법정동. 등기부/지적 등 법률상 주소의 기준이 되는 행정구역."""

    parent = models.ForeignKey(
        'self',
        verbose_name='상위 법정동',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='children',
    )

    class Meta:
        verbose_name = '법정동'
        verbose_name_plural = '법정동'
        ordering = ['code']
        indexes = [
            models.Index(fields=['level']),
        ]


class AdministrativeRegion(AbstractRegion):
    """행정동. 주민센터 등 행정 편의상 운영하는 행정구역."""

    parent = models.ForeignKey(
        'self',
        verbose_name='상위 행정동',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='children',
    )

    class Meta:
        verbose_name = '행정동'
        verbose_name_plural = '행정동'
        ordering = ['code']
        indexes = [
            models.Index(fields=['level']),
        ]


class RegionMapping(models.Model):
    """법정동 ↔ 행정동 N:M 매핑."""

    legal_region = models.ForeignKey(
        LegalRegion,
        verbose_name='법정동',
        on_delete=models.CASCADE,
        related_name='administrative_mappings',
    )
    administrative_region = models.ForeignKey(
        AdministrativeRegion,
        verbose_name='행정동',
        on_delete=models.CASCADE,
        related_name='legal_mappings',
    )
    is_active = models.BooleanField('유효 여부', default=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)

    class Meta:
        verbose_name = '법정동-행정동 매핑'
        verbose_name_plural = '법정동-행정동 매핑'
        ordering = ['legal_region', 'administrative_region']
        constraints = [
            models.UniqueConstraint(
                fields=['legal_region', 'administrative_region'],
                name='unique_legal_administrative_mapping',
            ),
        ]

    def __str__(self):
        return f'{self.legal_region} ↔ {self.administrative_region}'


class LegalRegionEnglishInfo(models.Model):
    """법정동 영문 정보. 영문도로명주소DB 기준, LegalRegion과 1:1 - 별도 배포 파일이라
    AddressAdditionalInfo와 같은 이유로 별도 테이블을 둔다(파일 경계 = 테이블 경계).
    원본은 지번/건물 단위로 반복되는 행이지만(source-schema-reference.md §15), 영문명
    자체는 법정동코드에만 종속되는 사실이라(실제 세종/서울 파일 전수 검사로 같은
    법정동코드의 영문명이 단 한 번도 충돌하지 않음을 확인) 정규화해 저장한다 -
    반복되는 원본 그대로 저장하지 않는다."""

    legal_region = models.OneToOneField(
        LegalRegion,
        verbose_name='법정동',
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='english_info',
    )
    english_sido_name = models.CharField('영문 시도명', max_length=40, blank=True)
    english_sigungu_name = models.CharField('영문 시군구명', max_length=40, blank=True)
    english_emd_name = models.CharField('영문 법정읍면동명', max_length=40, blank=True)
    english_ri_name = models.CharField('영문 법정리명', max_length=40, blank=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '법정동 영문정보'
        verbose_name_plural = '법정동 영문정보'

    def __str__(self):
        return f'{self.legal_region.code} 영문정보'


class RoadName(models.Model):
    """도로명 마스터. 도로명코드(12자) 단위로 고정되는 도로 자체 정보를 담는다."""

    code = models.CharField('도로명코드', max_length=12, unique=True)
    name = models.CharField('도로명', max_length=80)
    sido_name = models.CharField('시도명', max_length=40)
    sigungu_name = models.CharField('시군구명', max_length=40)
    is_active = models.BooleanField('사용 여부', default=True)
    grant_reason = models.TextField('부여사유', blank=True)
    effective_date = models.DateField('효력발생일', null=True, blank=True)
    abolished_date = models.DateField('말소일자', null=True, blank=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '도로명'
        verbose_name_plural = '도로명'
        ordering = ['code']

    def __str__(self):
        return f'{self.name} ({self.code})'


class EmdDivision(models.IntegerChoices):
    EUPMYEON = 0, '읍면'
    DONG = 1, '동'
    UNASSIGNED = 2, '미부여'


class RoadChangeHistoryReason(models.TextChoices):
    """변경이력사유 원본 코드값(0~4, 9). 정확한 의미는 실제 원천 파일 확보 후 검증 필요
    (doc/data-model/source-schema-reference.md 참고)."""

    REASON_0 = '0', '사유코드 0'
    REASON_1 = '1', '사유코드 1'
    REASON_2 = '2', '사유코드 2'
    REASON_3 = '3', '사유코드 3'
    REASON_4 = '4', '사유코드 4'
    REASON_9 = '9', '사유코드 9'


class RoadSegment(models.Model):
    """도로명이 지나는 읍면동 구간. 도로명코드+읍면동일련번호 단위로 실제 값이 달라지는 정보를 담는다."""

    road_name = models.ForeignKey(
        RoadName,
        verbose_name='도로명',
        on_delete=models.CASCADE,
        related_name='segments',
    )
    segment_no = models.CharField('읍면동일련번호', max_length=2)
    emd_division = models.IntegerField('읍면동구분', choices=EmdDivision.choices)
    emd_code = models.CharField(
        '읍면동코드', max_length=3, blank=True,
        help_text='법정동기준읍면동코드(3자리). LegalRegion과 FK 없이 참고용으로만 저장 '
                   '— 시군구코드(5)+읍면동코드(3)=8자리는 LegalRegion.code(10자리)에서 '
                   '리(2자리)가 빠져 유일하게 매칭되지 않는다.',
    )
    emd_name = models.CharField('읍면동명', max_length=40, blank=True)
    road_range_start = models.CharField('도로구간의 시작지점 기초번호', max_length=10, blank=True)
    road_range_end = models.CharField('도로구간 끝지점 기초번호', max_length=10, blank=True)
    change_history_reason = models.CharField(
        '변경이력사유', max_length=1, choices=RoadChangeHistoryReason.choices, blank=True,
    )
    change_history_info = models.CharField('변경이력정보', max_length=14, blank=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '도로명 구간'
        verbose_name_plural = '도로명 구간'
        ordering = ['road_name', 'segment_no']
        indexes = [
            models.Index(fields=['emd_code']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['road_name', 'segment_no'],
                name='unique_road_name_segment_no',
            ),
        ]

    def __str__(self):
        return f'{self.road_name.name} - {self.segment_no}'


class RoadNameEnglishInfo(models.Model):
    """도로명 영문 정보. 영문도로명주소DB 기준, RoadName과 1:1 - LegalRegionEnglishInfo와
    같은 이유(별도 배포 파일)로 별도 테이블. 영문 도로명도 도로명코드에만 종속되는
    사실임을 실데이터로 확인했다(같은 도로명코드의 영문명이 충돌한 적 없음)."""

    road_name = models.OneToOneField(
        RoadName,
        verbose_name='도로명',
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='english_info',
    )
    english_name = models.CharField('영문 도로명', max_length=80, blank=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '도로명 영문정보'
        verbose_name_plural = '도로명 영문정보'

    def __str__(self):
        return f'{self.road_name.code} 영문정보'


class Address(models.Model):
    """도로명주소. 주소DB "도로명주소" 테이블 기준. 지번 정보는 두지 않는다(AddressJibun 참고)."""

    class UndergroundType(models.IntegerChoices):
        GROUND = 0, '지상'
        UNDERGROUND = 1, '지하'
        AERIAL = 2, '공중'
        WATER = 3, '수상'

    class ChangeReasonCode(models.TextChoices):
        """변경사유코드. 31/34/63은 원천 문서에 안내된 의미가 있다(신규/수정/폐지).
        51/70/71/79는 실제 주소_변동분.txt 데이터에서 관찰되었으나 원천 문서에
        안내가 없어 의미 미확인 - 라벨은 코드값 그대로 둔다.
        근거: doc/data-model/etl-source-mapping.md §4, address-design-proposal-v2.md
        "ChangeReasonCode choices 보정" 절."""

        NEW = '31', '신규'
        MODIFIED = '34', '수정'
        ABOLISHED = '63', '폐지'
        UNKNOWN_51 = '51', '51'
        UNKNOWN_70 = '70', '70'
        UNKNOWN_71 = '71', '71'
        UNKNOWN_79 = '79', '79'

    management_no = models.CharField('관리번호', max_length=25, unique=True)
    road_segment = models.ForeignKey(
        RoadSegment,
        verbose_name='도로명 구간',
        on_delete=models.PROTECT,
        related_name='addresses',
    )
    is_underground = models.IntegerField('지하여부', choices=UndergroundType.choices)
    building_main_no = models.CharField('건물본번', max_length=5, blank=True)
    building_sub_no = models.CharField('건물부번', max_length=5, blank=True)
    basic_area_no = models.CharField(
        '기초구역번호', max_length=5, blank=True,
        help_text='AddressAdditionalInfo.postal_code(우편번호)와는 원본 스키마상 별개 '
                   '개념이므로 값을 섞어 쓰지 않는다.',
    )
    change_reason_code = models.CharField(
        '변경사유코드', max_length=2, choices=ChangeReasonCode.choices, blank=True,
    )
    is_active = models.BooleanField('유효 여부', default=True)
    notice_date = models.DateField('고시일자', null=True, blank=True)
    previous_road_address = models.CharField(
        '변경전도로명주소', max_length=25, blank=True,
        help_text='관리번호(25자)와 길이가 같아 이전 레코드의 관리번호를 가리키는 '
                   '포인터일 가능성이 있다(추후검증) - 원본 그대로 raw 보존, FK 없음.',
    )
    has_detail_address = models.BooleanField('상세주소부여여부', default=False)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '도로명주소'
        verbose_name_plural = '도로명주소'
        ordering = ['management_no']
        indexes = [
            models.Index(fields=['is_active']),
        ]

    def __str__(self):
        return self.management_no

    def matching_buildings(self):
        """소프트 링크로 매칭되는 Building 후보를 조회한다. `Building.matching_addresses()`의
        역방향 - 하드 FK가 아니므로(Django `related_name` 없음) QuerySet을 반환한다
        (0/1/여러 건 가능). road_segment + is_underground + building_main_no +
        building_sub_no 조합이 일치하는 Building을 찾는다. 매칭이 항상 존재/유일한지는
        실데이터로 검증되지 않았다(doc/data-model/building-design-proposal.md §2 TODO
        참고, 양방향 동일). 설계 근거: doc/design/address-search-design-proposal.md §4.2.
        """
        return Building.objects.filter(**_address_building_soft_link_kwargs(self))

    def matching_detail_addresses(self):
        """소프트 링크로 매칭되는 Building(들)의 상세주소(DetailAddress)를 전부 모아
        반환한다. DetailAddress는 Address가 아니라 Building에 하드 FK로 붙어 있어
        (related_name='detail_addresses') 이 조회는 matching_buildings()를 한 번 더
        거친다 - Building 자체가 소프트 링크이므로 그 불확실성을 그대로 물려받는다.
        building__in에 QuerySet을 그대로 넘겨 매칭 Building이 여러 건이어도 쿼리는
        하나다(N+1 아님). 설계 근거: doc/design/address-search-design-proposal.md §8.1.
        """
        return DetailAddress.objects.filter(building__in=self.matching_buildings())

    def matching_administrative_regions(self):
        """대표지번의 legal_region을 RegionMapping으로 조회해 매핑된
        AdministrativeRegion을 반환한다. N:M 관계라 0/1/여러 건 가능(QuerySet).
        대표지번이 없으면(§5 "지번 적재 보류" 상태) 그 원인을 여기서 다시 판별하지
        않고 빈 QuerySet만 반환한다 - 상세 화면의 "지번" 섹션이 이미 원인을 보여준다.
        설계 근거: doc/design/address-search-design-proposal.md §10.2.
        """
        representative_jibun = self.jibuns.filter(is_representative=True).first()
        if representative_jibun is None:
            return AdministrativeRegion.objects.none()
        return AdministrativeRegion.objects.filter(
            legal_mappings__legal_region=representative_jibun.legal_region,
            legal_mappings__is_active=True,
        )


class AddressJibun(models.Model):
    """지번. 주소DB "지번" 테이블 기준 - 대표지번/관련지번을 is_representative로 통합."""

    address = models.ForeignKey(
        Address,
        verbose_name='도로명주소',
        on_delete=models.CASCADE,
        related_name='jibuns',
    )
    sequence_no = models.CharField('일련번호', max_length=3)
    legal_region = models.ForeignKey(
        LegalRegion,
        verbose_name='법정동',
        on_delete=models.PROTECT,
        related_name='address_jibuns',
    )
    is_mountain = models.BooleanField('산여부', default=False)
    jibun_main_no = models.CharField('지번본번', max_length=4, blank=True)
    jibun_sub_no = models.CharField('지번부번', max_length=4, blank=True)
    is_representative = models.BooleanField('대표여부', default=False)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '지번'
        verbose_name_plural = '지번'
        ordering = ['address', 'sequence_no']
        constraints = [
            models.UniqueConstraint(
                fields=['address', 'sequence_no'],
                name='unique_address_jibun_sequence_no',
            ),
            models.UniqueConstraint(
                fields=['address'],
                condition=models.Q(is_representative=True),
                name='unique_representative_jibun_per_address',
            ),
        ]

    def __str__(self):
        marker = '대표' if self.is_representative else '관련'
        return f'{self.address.management_no} - {self.sequence_no}({marker})'


class AddressAdditionalInfo(models.Model):
    """부가정보. 주소DB "부가정보" 테이블 기준, Address와 1:1(같은 엔티티의 테이블 스플리팅
    - Region/Road/AddressJibun의 surrogate PK 관례와 달리 OneToOneField(primary_key=True)를
    쓴다)."""

    address = models.OneToOneField(
        Address,
        verbose_name='도로명주소',
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='additional_info',
    )
    administrative_region_code = models.CharField('행정동코드', max_length=10, blank=True)
    administrative_region_name = models.CharField('행정동명', max_length=20, blank=True)
    postal_code = models.CharField(
        '우편번호', max_length=5, blank=True,
        help_text='Address.basic_area_no(기초구역번호)와는 원본 스키마상 별개 개념.',
    )
    postal_serial_no = models.CharField(
        '우편번호일련번호', max_length=3, null=True, blank=True,
        help_text='2015.8.1 이후 미제공.',
    )
    mass_delivery_place_name = models.CharField(
        '다량배달처명', max_length=40, null=True, blank=True,
        help_text='2015.8.1 이후 미제공.',
    )
    building_register_name = models.CharField('건축물대장건물명', max_length=40, blank=True)
    sigungu_building_name = models.CharField('시군구용건물명', max_length=40, blank=True)
    is_apartment_complex = models.BooleanField('공동주택여부', default=False)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '도로명주소 부가정보'
        verbose_name_plural = '도로명주소 부가정보'

    def __str__(self):
        return f'{self.address.management_no} 부가정보'


def _address_building_soft_link_kwargs(source):
    """Building<->Address 소프트 링크 매칭 키(4개 필드, 두 모델에 이름이 동일하게 존재)를
    dict 하나로 만든다. `Building.matching_addresses()`/`Address.matching_buildings()`가
    이 키를 각자 하드코딩하면 나중에 매칭 키가 바뀔 때 한쪽만 고치고 다른 쪽을 빠뜨릴
    위험이 있다 - 대칭이 항상 보장돼야 하는 관계라 정의를 한 곳으로 모은다. `address.services`가
    아니라 여기(models.py)에 두는 이유: `services.py`가 이미 `from .models import Address, ...`를
    쓰고 있어(모듈 최상단 import), 반대 방향으로 `models.py`가 `services.py`를 다시 import하면
    순환 임포트가 된다 - 두 모델 자신만 다루는 단순 필터 헬퍼라 services.py의 "여러 모델을
    가로지르는 조합 로직"이라는 역할과도 성격이 다르다(단일 모델 조회는 그동안 모델
    메서드로 둬 온 이 프로젝트의 관례와 동일).
    설계 근거: doc/design/address-search-design-proposal.md §4.2.
    """
    return {
        'road_segment': source.road_segment,
        'is_underground': source.is_underground,
        'building_main_no': source.building_main_no,
        'building_sub_no': source.building_sub_no,
    }


class Building(models.Model):
    """건물. 건물DB "건물정보" 탭 기준.

    road_segment + is_underground + building_main_no + building_sub_no 조합이
    Address와의 소프트 링크 매칭 키다 - 원본에 Building이 Address를 직접
    가리키는 컬럼이 없어 하드 FK를 두지 않는다(matching_addresses() 참고).
    설계 근거: doc/data-model/building-design-proposal.md §2.
    """

    class ChangeReasonCode(models.TextChoices):
        NEW = '31', '신규'
        MODIFIED = '34', '변동'
        ABOLISHED = '63', '폐지'
        PARTIAL_ABOLISHED_IN_GROUP = '72', '건물군내일부건물폐지'
        PARTIAL_CREATED_IN_GROUP = '73', '건물군내일부건물생성'

    building_mgmt_no = models.CharField('건물관리번호', max_length=25, unique=True)
    legal_region = models.ForeignKey(
        LegalRegion,
        verbose_name='법정동',
        on_delete=models.PROTECT,
        related_name='buildings',
    )
    road_segment = models.ForeignKey(
        RoadSegment,
        verbose_name='도로명 구간',
        on_delete=models.PROTECT,
        related_name='buildings',
        help_text='Address와의 소프트 링크 매칭 키 중 하나(is_underground/'
                   'building_main_no/building_sub_no와 함께) - matching_addresses() 참고.',
    )
    is_underground = models.IntegerField(
        '지하여부', choices=Address.UndergroundType.choices,
        help_text='Address.UndergroundType과 동일한 코드 체계를 재사용한다. '
                   'Address와의 소프트 링크 매칭 키 중 하나.',
    )
    building_main_no = models.CharField(
        '건물본번', max_length=5, blank=True,
        help_text='Address와의 소프트 링크 매칭 키 중 하나.',
    )
    building_sub_no = models.CharField(
        '건물부번', max_length=5, blank=True,
        help_text='Address와의 소프트 링크 매칭 키 중 하나.',
    )
    is_mountain = models.BooleanField('산여부', default=False)
    jibun_main_no = models.CharField('지번본번', max_length=4, blank=True)
    jibun_sub_no = models.CharField('지번부번', max_length=4, blank=True)
    building_register_name = models.CharField('건축물대장건물명', max_length=40, blank=True)
    detail_building_name = models.CharField('상세건물명', max_length=100, blank=True)
    sigungu_building_name = models.CharField('시군구용건물명', max_length=40, blank=True)
    is_apartment_complex = models.BooleanField('공동주택여부', default=False)
    administrative_region_code = models.CharField('행정동코드', max_length=10, blank=True)
    administrative_region_name = models.CharField('행정동명', max_length=20, blank=True)
    postal_code = models.CharField('우편번호', max_length=5, blank=True)
    postal_serial_no = models.CharField(
        '우편일련번호', max_length=3, null=True, blank=True,
        help_text='2015.8.1 이후 미제공.',
    )
    mass_delivery_place_name = models.CharField(
        '다량배달처명', max_length=40, null=True, blank=True,
        help_text='2015.8.1 이후 미제공.',
    )
    change_reason_code = models.CharField(
        '이동사유코드', max_length=2, choices=ChangeReasonCode.choices, blank=True,
    )
    is_active = models.BooleanField('유효 여부', default=True)
    notice_date = models.DateField('고시일자', null=True, blank=True)
    previous_road_address = models.CharField(
        '변동전도로명주소', max_length=25, blank=True,
        help_text='관리번호(25자)와 길이가 같아 이전 레코드의 관리번호를 가리키는 '
                   '포인터일 가능성이 있다(추후검증) - 원본 그대로 raw 보존, FK 없음.',
    )
    basic_area_no = models.CharField('기초구역번호', max_length=5, blank=True)
    has_detail_address = models.BooleanField('상세주소여부', default=False)
    remark1 = models.CharField('비고1', max_length=15, blank=True)
    remark2 = models.CharField('비고2', max_length=15, blank=True)
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '건물'
        verbose_name_plural = '건물'
        ordering = ['building_mgmt_no']
        indexes = [
            models.Index(fields=['is_active']),
            models.Index(
                fields=['road_segment', 'is_underground', 'building_main_no', 'building_sub_no'],
                name='building_address_softlink_idx',
            ),
        ]

    def __str__(self):
        return self.building_mgmt_no

    def matching_addresses(self):
        """소프트 링크로 매칭되는 Address 후보를 조회한다.

        하드 FK가 아니므로 0건, 1건, 또는 여러 건일 수 있다 - 그래서 단일 값이
        아니라 QuerySet을 반환한다. road_segment + is_underground +
        building_main_no + building_sub_no 조합이 일치하는 Address를 찾는다.
        매칭이 항상 존재/유일한지는 실데이터로 검증되지 않았다
        (doc/data-model/building-design-proposal.md §2 TODO 참고).
        """
        return Address.objects.filter(**_address_building_soft_link_kwargs(self))


class UndergroundDetailType(models.IntegerChoices):
    NORMAL = 0, '일반'
    UNDERGROUND = 1, '지하'


class DetailAddress(models.Model):
    """상세주소. "상세주소 표시" 스키마 기준(§3) - "상세주소 동 표시"(§4)는 별도
    모델 없이 floor_seq_no/ho_seq_no/ho_suffix_seq_no가 모두 0인 행으로
    통합 표현한다. 설계 근거: doc/data-model/detail-address-design-proposal.md.
    """

    sigungu_code = models.CharField('시군구코드', max_length=5)
    dong_seq_no = models.PositiveIntegerField('동일련번호')
    floor_seq_no = models.PositiveIntegerField(
        '층일련번호', default=0,
        help_text='없으면 0(원본 스키마의 sentinel 값 그대로 - NULL을 쓰지 않는다).',
    )
    ho_seq_no = models.PositiveIntegerField(
        '호일련번호', default=0,
        help_text='없으면 0(원본 스키마의 sentinel 값 그대로 - NULL을 쓰지 않는다).',
    )
    ho_suffix_seq_no = models.PositiveIntegerField(
        '호접미사일련번호', default=0,
        help_text='없으면 0(원본 스키마의 sentinel 값 그대로 - NULL을 쓰지 않는다).',
    )
    dong_name = models.CharField('동명칭', max_length=50, blank=True)
    floor_name = models.CharField('층명칭', max_length=50, blank=True)
    ho_name = models.CharField('호명칭', max_length=50, blank=True)
    ho_suffix_name = models.CharField(
        '호접미사명칭', max_length=10, blank=True, help_text='예: 101호A/101호B.',
    )
    is_underground_detail = models.IntegerField(
        '지하구분', choices=UndergroundDetailType.choices,
        help_text='이 상세주소 행 자체의 속성(0:일반/1:지하)이다 - Building.is_underground'
                   '(연계Key3, 지상/지하/공중/수상 4값)와는 다른 별개 필드이므로 혼동하지 않는다.',
    )
    building = models.ForeignKey(
        Building,
        verbose_name='건물',
        on_delete=models.PROTECT,
        related_name='detail_addresses',
    )
    road_address_mgmt_no = models.CharField(
        '도로명주소관리번호', max_length=26, blank=True,
        help_text='"도로명주소 한글" 기준 26자리 자연키(폐기된 원천). '
                   'Address.management_no("주소DB" 기준 25자리)와 자릿수가 달라 '
                   '호환되지 않는다 - 참고용 원본 보존이며 이 프로젝트 내 조인 키로 쓰지 않는다.',
    )
    change_reason_code = models.CharField(
        '이동사유코드', max_length=2, choices=Address.ChangeReasonCode.choices, blank=True,
    )
    created_at = models.DateTimeField('생성일시', auto_now_add=True)
    updated_at = models.DateTimeField('수정일시', auto_now=True)

    class Meta:
        verbose_name = '상세주소'
        verbose_name_plural = '상세주소'
        ordering = ['sigungu_code', 'dong_seq_no', 'floor_seq_no', 'ho_seq_no', 'ho_suffix_seq_no']
        constraints = [
            models.UniqueConstraint(
                fields=[
                    'sigungu_code', 'dong_seq_no', 'floor_seq_no',
                    'ho_seq_no', 'ho_suffix_seq_no',
                ],
                name='unique_detail_address_natural_key',
            ),
        ]

    def __str__(self):
        return (
            f'{self.sigungu_code}-{self.dong_seq_no}-{self.floor_seq_no}-'
            f'{self.ho_seq_no}-{self.ho_suffix_seq_no}'
        )
