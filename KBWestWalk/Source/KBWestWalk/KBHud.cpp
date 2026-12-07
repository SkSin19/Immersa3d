#include "KBHud.h"
#include "KBPlayerController.h"
#include "KBShopVolume.h"
#include "Widgets/SOverlay.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SSpacer.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/Images/SImage.h"
#include "Styling/SlateTypes.h"
#include "Styling/CoreStyle.h"
#include "Brushes/SlateColorBrush.h"
#include "Brushes/SlateRoundedBoxBrush.h"

#define LOCTEXT_NAMESPACE "KBHud"

namespace KBStyle
{
	static const FLinearColor Glass(0.015f, 0.018f, 0.026f, 0.80f);   // panel background
	static const FLinearColor Accent(0.86f, 0.68f, 0.38f, 1.f);       // warm gold
	static const FLinearColor Text(0.95f, 0.95f, 0.95f, 1.f);
	static const FLinearColor Dim(0.62f, 0.64f, 0.68f, 1.f);
	static const FLinearColor Ink(0.06f, 0.05f, 0.04f, 1.f);

	static FSlateFontInfo Font(int32 Size, bool bBold = false)
	{
		return FCoreStyle::GetDefaultFontStyle(bBold ? "Bold" : "Regular", Size);
	}
	static const FSlateBrush* White() { return FCoreStyle::Get().GetBrush("WhiteBrush"); }
	static const FSlateBrush* Round(float R)
	{
		// one white rounded brush per radius; tinted by BorderBackgroundColor / ColorAndOpacity
		static TMap<int32, TSharedPtr<FSlateRoundedBoxBrush>> Cache;
		TSharedPtr<FSlateRoundedBoxBrush>& B = Cache.FindOrAdd(FMath::RoundToInt(R));
		if (!B.IsValid()) B = MakeShared<FSlateRoundedBoxBrush>(FLinearColor::White, R);
		return B.Get();
	}
	// rounded white button skin: ButtonColorAndOpacity then gives the exact colour per state
	static const FButtonStyle& Button()
	{
		static const FButtonStyle S = FButtonStyle()
			.SetNormal(FSlateRoundedBoxBrush(FLinearColor::White, 6.f))
			.SetHovered(FSlateRoundedBoxBrush(FLinearColor::White, 6.f))
			.SetPressed(FSlateRoundedBoxBrush(FLinearColor(0.8f, 0.8f, 0.8f), 6.f))
			.SetNormalPadding(FMargin(0)).SetPressedPadding(FMargin(0));
		return S;
	}
}

static TSharedRef<SWidget> Panel(const TSharedRef<SWidget>& Content, FMargin Pad = FMargin(18, 16))
{
	using namespace KBStyle;
	return SNew(SBorder).BorderImage(Round(12)).BorderBackgroundColor(Glass).Padding(Pad)[Content];
}

void SKBHud::Construct(const FArguments& InArgs)
{
	Owner = InArgs._Owner;
	using namespace KBStyle;

	ChildSlot
	[
		SNew(SOverlay)

		// left navigation rail: title + grouped buttons
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(24, 24)
		[ MakeNavRail() ]

		// legend + hover tag, top-right (ground floor mode)
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(24, 24)
		[
			SNew(SBox).WidthOverride(240)
			.Visibility_Lambda([this]() {
				AKBPlayerController* PC = Owner.Get();
				return PC && PC->GetMode() == EKBMode::GroundFloor ? EVisibility::Visible : EVisibility::Collapsed; })
			[
				Panel(SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 10)
				[ SNew(STextBlock).Text(LOCTEXT("GF", "GROUND FLOOR  ·  RETAIL")).Font(Font(10, true)).ColorAndOpacity(Accent) ]
				+ SVerticalBox::Slot().AutoHeight() [ MakeLegendRow(AKBShopVolume::StatusColor("available"), LOCTEXT("Av", "Available"), "available") ]
				+ SVerticalBox::Slot().AutoHeight() [ MakeLegendRow(AKBShopVolume::StatusColor("hold"), LOCTEXT("Ho", "On hold"), "hold") ]
				+ SVerticalBox::Slot().AutoHeight() [ MakeLegendRow(AKBShopVolume::StatusColor("sold"), LOCTEXT("So", "Sold"), "sold") ]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 10, 0, 0)
				[ SNew(SBox).HeightOverride(1) [ SNew(SImage).Image(White()).ColorAndOpacity(FLinearColor(1, 1, 1, 0.12f)) ] ]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 10, 0, 0)
				[ SNew(STextBlock).Font(Font(11, true)).ColorAndOpacity(Text)
					.Text_Lambda([this]() {
						AKBPlayerController* PC = Owner.Get();
						AKBShopVolume* H = PC ? PC->GetHovered() : nullptr;
						return H ? FText::Format(LOCTEXT("Hov", "{0}  ·  {1} m²"), FText::FromString(H->GetShop().Id),
							FText::AsNumber(FMath::RoundToInt(H->GetShop().AreaM2)))
							: LOCTEXT("Pick", "Hover or click a shop"); }) ])
			]
		]

		// shop info card, right
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Center).Padding(24, 0)
		[ MakeInfoPanel() ]

		// error banner (missing data)
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Top).Padding(0, 90)
		[
			SNew(STextBlock).Font(Font(12, true)).ColorAndOpacity(FLinearColor(1, 0.4f, 0.3f))
			.Text_Lambda([this]() { AKBPlayerController* PC = Owner.Get();
				return PC ? FText::FromString(PC->GetLoadError()) : FText::GetEmpty(); })
		]

		// context hint (+ back button inside), bottom centre
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Bottom).Padding(0, 0, 0, 22)
		[ MakeBottomBar() ]
	];
}

TSharedRef<SWidget> SKBHud::MakeButton(const FText& Label, TFunction<void()> OnClick, TFunction<bool()> IsActive)
{
	// compact pill button (card actions, back)
	using namespace KBStyle;
	return SNew(SButton)
		.ButtonStyle(&Button())
		.ButtonColorAndOpacity_Lambda([IsActive]() {
			return FSlateColor(IsActive && IsActive() ? Accent : FLinearColor(1, 1, 1, 0.10f)); })
		.ContentPadding(FMargin(18, 9))
		.HAlign(HAlign_Center)
		.OnClicked_Lambda([OnClick]() { if (OnClick) OnClick(); return FReply::Handled(); })
		[
			SNew(STextBlock).Text(Label).Font(Font(11, true))
			.ColorAndOpacity_Lambda([IsActive]() { return FSlateColor(IsActive && IsActive() ? Ink : Text); })
		];
}

TSharedRef<SWidget> SKBHud::MakeNavButton(const FText& Label, const FText& Sub, TFunction<void()> OnClick, TFunction<bool()> IsActive)
{
	// full-width rail item: gold bar + tinted fill when active, soft fill on hover
	using namespace KBStyle;
	TSharedPtr<SButton> Btn;
	TSharedRef<SButton> B = SAssignNew(Btn, SButton)
		.ButtonStyle(&Button())
		.ContentPadding(FMargin(0))
		.OnClicked_Lambda([OnClick]() { if (OnClick) OnClick(); return FReply::Handled(); });
	TWeakPtr<SButton> WeakBtn = Btn;
	B->SetColorAndOpacity(FLinearColor::White);
	B->SetBorderBackgroundColor(TAttribute<FSlateColor>::CreateLambda([IsActive, WeakBtn]() {
		const bool bOn = IsActive && IsActive();
		const bool bHover = WeakBtn.IsValid() && WeakBtn.Pin()->IsHovered();
		return FSlateColor(bOn ? FLinearColor(0.86f, 0.68f, 0.38f, 0.22f) : FLinearColor(1, 1, 1, bHover ? 0.12f : 0.035f)); }));
	B->SetContent(
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth()
		[ SNew(SBox).WidthOverride(3)
			[ SNew(SImage).Image(White()).ColorAndOpacity_Lambda([IsActive]() {
				return FSlateColor(IsActive && IsActive() ? Accent : FLinearColor(0, 0, 0, 0)); }) ] ]
		+ SHorizontalBox::Slot().FillWidth(1).Padding(FMargin(14, 9, 12, 9))
		[
			SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight()
			[ SNew(STextBlock).Text(Label).Font(Font(12, true))
				.ColorAndOpacity_Lambda([IsActive]() { return FSlateColor(IsActive && IsActive() ? Accent : Text); }) ]
			+ SVerticalBox::Slot().AutoHeight()
			[ SNew(STextBlock).Text(Sub).Font(Font(9)).ColorAndOpacity(Dim)
				.Visibility(Sub.IsEmpty() ? EVisibility::Collapsed : EVisibility::Visible) ]
		]);
	return SNew(SBox).Padding(FMargin(0, 2)) [ B ];
}

TSharedRef<SWidget> SKBHud::MakeSection(const FText& Title)
{
	using namespace KBStyle;
	return SNew(SBox).Padding(FMargin(2, 18, 0, 8))
		[ SNew(STextBlock).Text(Title).Font(Font(10, true)).ColorAndOpacity(Dim).MinDesiredWidth(10) ];
}

TSharedRef<SWidget> SKBHud::MakeNavRail()
{
	using namespace KBStyle;
	TSharedRef<SVerticalBox> Col = SNew(SVerticalBox);

	// title block
	Col->AddSlot().AutoHeight()
	[ SNew(STextBlock).Text(LOCTEXT("Title", "KB WEST WALK")).Font(Font(22, true)).ColorAndOpacity(Text) ];
	Col->AddSlot().AutoHeight().Padding(0, 2, 0, 0)
	[ SNew(STextBlock).Text(LOCTEXT("Sub", "Greater Noida  ·  Retail & Commercial")).Font(Font(10)).ColorAndOpacity(Accent) ];
	Col->AddSlot().AutoHeight().Padding(0, 12, 0, 0)
	[ SNew(SBox).HeightOverride(1) [ SNew(SImage).Image(White()).ColorAndOpacity(FLinearColor(0.86f, 0.68f, 0.38f, 0.35f)) ] ];

	Col->AddSlot().AutoHeight()[ MakeSection(LOCTEXT("SecOv", "OVERVIEW")) ];
	Col->AddSlot().AutoHeight()[ MakeNavButton(LOCTEXT("Ext", "Exterior"), LOCTEXT("ExtS", "Tower, podium & surroundings"),
		[this]() { if (AKBPlayerController* PC = Owner.Get()) PC->GoExterior(); },
		[this]() { AKBPlayerController* PC = Owner.Get(); return PC && PC->GetMode() == EKBMode::Exterior; }) ];
	Col->AddSlot().AutoHeight()[ MakeNavButton(LOCTEXT("Gf", "Ground Floor Plan"), LOCTEXT("GfS", "Shops by availability"),
		[this]() { if (AKBPlayerController* PC = Owner.Get()) PC->GoGroundFloor(); },
		[this]() { AKBPlayerController* PC = Owner.Get(); return PC && PC->GetMode() == EKBMode::GroundFloor; }) ];

	if (AKBPlayerController* PC = Owner.Get())
	{
		const TArray<FKBViewpoint>& VPs = PC->GetData().Viewpoints;
		bool bHeader = false;
		for (int32 i = 0; i < VPs.Num(); ++i)
		{
			if (VPs[i].Name.StartsWith(TEXT("GF-"))) continue;   // per-shop viewpoints are reached via WALK IN
			if (!bHeader) { Col->AddSlot().AutoHeight()[ MakeSection(LOCTEXT("SecWalk", "WALK-THROUGH")) ]; bHeader = true; }
			Col->AddSlot().AutoHeight()[ MakeNavButton(FText::FromString(VPs[i].Name), FText::GetEmpty(),
				[this, i]() { if (AKBPlayerController* P = Owner.Get()) P->GoViewpoint(i); },
				[this, i]() { AKBPlayerController* P = Owner.Get(); return P && P->GetMode() == EKBMode::Interior && P->GetActiveViewpoint() == i; }) ];
		}
	}

	Col->AddSlot().AutoHeight().Padding(0, 16, 0, 0)
	[ SNew(SBox).HeightOverride(1) [ SNew(SImage).Image(White()).ColorAndOpacity(FLinearColor(1, 1, 1, 0.08f)) ] ];
	Col->AddSlot().AutoHeight().Padding(0, 10, 0, 0).HAlign(HAlign_Left)
	[ MakeButton(LOCTEXT("Exit", "Exit"), [this]() { if (AKBPlayerController* PC = Owner.Get()) PC->QuitShowcase(); }, nullptr) ];

	return SNew(SBox).WidthOverride(286) [ Panel(Col, FMargin(18, 18, 18, 16)) ];
}

TSharedRef<SWidget> SKBHud::MakeLegendRow(const FLinearColor& Color, const FText& Label, const FString& Status)
{
	using namespace KBStyle;
	return SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0, 4, 10, 4)
		[ SNew(SBox).WidthOverride(12).HeightOverride(12) [ SNew(SImage).Image(Round(3)).ColorAndOpacity(Color) ] ]
		+ SHorizontalBox::Slot().FillWidth(1).VAlign(VAlign_Center)
		[ SNew(STextBlock).Text(Label).Font(Font(11)).ColorAndOpacity(Text) ]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[ SNew(STextBlock).Font(Font(11, true)).ColorAndOpacity(Dim)
			.Text_Lambda([this, Status]() { AKBPlayerController* PC = Owner.Get();
				return FText::AsNumber(PC ? PC->CountStatus(Status) : 0); }) ];
}

TSharedRef<SWidget> SKBHud::MakeInfoPanel()
{
	using namespace KBStyle;
	auto Sel = [this]() -> AKBShopVolume* { AKBPlayerController* PC = Owner.Get(); return PC ? PC->GetSelected() : nullptr; };

	return SNew(SBox).WidthOverride(300)
	.Visibility_Lambda([Sel]() { return Sel() ? EVisibility::Visible : EVisibility::Collapsed; })
	[
		Panel(SNew(SVerticalBox)
			+ SVerticalBox::Slot().AutoHeight()
			[ SNew(STextBlock).Font(Font(9, true)).ColorAndOpacity(Accent).Text(LOCTEXT("Unit", "RETAIL UNIT")) ]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 2, 0, 4)
			[ SNew(STextBlock).Font(Font(30, true)).ColorAndOpacity(Text)
				.Text_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S ? FText::FromString(S->GetShop().Id) : FText::GetEmpty(); }) ]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 14)
			[ SNew(STextBlock).Font(Font(11)).ColorAndOpacity(Dim).WrapTextAt(250)
				.Visibility_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S && !S->GetShop().Tenant.IsEmpty() ? EVisibility::Visible : EVisibility::Collapsed; })
				.Text_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S ? FText::FromString(S->GetShop().Tenant) : FText::GetEmpty(); }) ]
			// key figures
			+ SVerticalBox::Slot().AutoHeight()
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().FillWidth(1)
				[ SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight().Padding(0, 2, 0, 2) [ SNew(STextBlock).Font(Font(10)).ColorAndOpacity(Dim).Text(LOCTEXT("AreaL", "AREA")) ]
					+ SVerticalBox::Slot().AutoHeight() [ SNew(STextBlock).Font(Font(15, true)).ColorAndOpacity(Text)
						.Text_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S ? FText::Format(LOCTEXT("AreaV", "{0} m²"), FText::AsNumber(FMath::RoundToInt(S->GetShop().AreaM2))) : FText::GetEmpty(); }) ]
					+ SVerticalBox::Slot().AutoHeight() [ SNew(STextBlock).Font(Font(9)).ColorAndOpacity(Dim)
						.Text_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S ? FText::Format(LOCTEXT("SqFt", "{0} sq ft"), FText::AsNumber(FMath::RoundToInt(S->GetShop().AreaM2 * 10.7639f))) : FText::GetEmpty(); }) ] ]
				+ SHorizontalBox::Slot().FillWidth(1)
				[ SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight().Padding(0, 2, 0, 2) [ SNew(STextBlock).Font(Font(10)).ColorAndOpacity(Dim).Text(LOCTEXT("HtL", "CLEAR HEIGHT")) ]
					+ SVerticalBox::Slot().AutoHeight() [ SNew(STextBlock).Font(Font(15, true)).ColorAndOpacity(Text)
						.Text_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S ? FText::Format(LOCTEXT("HtV", "{0} m"), FText::AsNumber(FMath::RoundToFloat(S->GetShop().Height * 10) / 10)) : FText::GetEmpty(); }) ] ]
			]
			// status chip
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 12, 0, 0).HAlign(HAlign_Left)
			[
				SNew(SBorder).BorderImage(Round(10)).Padding(FMargin(10, 4))
				.BorderBackgroundColor_Lambda([Sel]() { AKBShopVolume* S = Sel();
					FLinearColor C = S ? AKBShopVolume::StatusColor(S->GetShop().Status) : FLinearColor::Gray; C.A = 0.25f; return FSlateColor(C); })
				[ SNew(STextBlock).Font(Font(10, true))
					.ColorAndOpacity_Lambda([Sel]() { AKBShopVolume* S = Sel(); return FSlateColor(S ? AKBShopVolume::StatusColor(S->GetShop().Status) : FLinearColor::Gray); })
					.Text_Lambda([Sel]() { AKBShopVolume* S = Sel(); return S ? FText::FromString(S->GetShop().Status.ToUpper()) : FText::GetEmpty(); }) ]
			]
			+ SVerticalBox::Slot().AutoHeight().Padding(0, 12, 0, 14)
			[ SNew(STextBlock).Font(Font(9)).ColorAndOpacity(Dim).AutoWrapText(true)
				.Text(LOCTEXT("Ph", "Area measured from the architectural model. Status is indicative.")) ]
			+ SVerticalBox::Slot().AutoHeight()
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().FillWidth(1).Padding(0, 0, 6, 0)
				[ MakeButton(LOCTEXT("Walk", "WALK IN"), [this]() { if (AKBPlayerController* PC = Owner.Get()) PC->WalkIntoSelected(); }, []() { return true; }) ]
				+ SHorizontalBox::Slot().AutoWidth()
				[ MakeButton(LOCTEXT("Close", "CLOSE"), [this]() { if (AKBPlayerController* PC = Owner.Get()) PC->ClearSelection(); }, nullptr) ]
			], FMargin(22, 18))
	];
}

TSharedRef<SWidget> SKBHud::MakeBottomBar()
{
	using namespace KBStyle;
	auto IsInterior = [this]() { AKBPlayerController* PC = Owner.Get(); return PC && PC->GetMode() == EKBMode::Interior; };
	return SNew(SBorder).BorderImage(Round(18)).BorderBackgroundColor(Glass).Padding(FMargin(8, 6))
	[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(0, 0, 6, 0)
		[
			SNew(SBox).Visibility_Lambda([IsInterior]() { return IsInterior() ? EVisibility::Visible : EVisibility::Collapsed; })
			[ MakeButton(LOCTEXT("Back", "←  BACK TO PLAN"), [this]() { if (AKBPlayerController* PC = Owner.Get()) PC->GoGroundFloor(); }, nullptr) ]
		]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(12, 6)
		[
			SNew(STextBlock).Font(Font(10)).ColorAndOpacity(Dim)
			.Text_Lambda([this]() {
				AKBPlayerController* PC = Owner.Get();
				const EKBMode M = PC ? PC->GetMode() : EKBMode::Exterior;
				if (M == EKBMode::GroundFloor) return LOCTEXT("HintGF", "Click a shop for details   ·   Drag to orbit   ·   Right-drag to pan   ·   Scroll to zoom");
				if (M == EKBMode::Interior) return LOCTEXT("HintIn", "Drag to look around   ·   Scroll to zoom   ·   Esc to go back");
				return LOCTEXT("HintEx", "Drag to orbit   ·   Right-drag to pan   ·   Scroll to zoom"); })
		]
	];
}

#undef LOCTEXT_NAMESPACE
