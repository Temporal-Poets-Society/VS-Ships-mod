using System;
using System.Collections.Generic;
using System.Linq;
using Vintagestory.API.Common;
using Vintagestory.API.Config;

namespace Hansa
{
    /// <summary>How much of each material a ship takes, as a share of her true size (ModConfig/ships.json, "Shipbuilding"). A site keeps the shares it was begun with.</summary>
    public class BuildingShares
    {
        public const float Default = 0.5f;
        public float Wood = Default, Iron = Default, Rope = Default, Cloth = Default, Oakum = Default;

        public double Of(string setting) => setting switch
        {
            "wood" => Wood,
            "iron" => Iron,
            "rope" => Rope,
            "cloth" => Cloth,
            "oakum" => Oakum,
            _ => 1
        };

        /// <summary>Whole items: a share rounds up, and nothing that is needed comes to none.</summary>
        public int Whole(SiteItem i) => (int)Math.Ceiling(i.Amount * Math.Max(0, Of(i.Setting)) - 1e-6);
    }

    /// <summary>
    /// The items a building step names: "game:debarkedlog-wood-ud" is a debarked log of any wood, "game:plank-conifer" a plank of a
    /// conifer. The first wood put in is the ship's, for each of the two.
    /// </summary>
    public static class SiteMaterials
    {
        static readonly string[] Conifers = { "pine", "larch", "redwood", "baldcypress" };
        static readonly string[] Kinds = { "conifer", "wood" };

        /// <summary>"wood", "conifer" or null for an item that is the same whatever the wood.</summary>
        public static string KindOf(string item) => Kinds.FirstOrDefault(k => item.Split('-').Contains(k));

        /// <summary>Is this stack what the item stands for? kinds: the ship's woods so far; wood: the one this stack is of, or null.</summary>
        public static bool Matches(ItemStack stack, string item, IReadOnlyDictionary<string, string> kinds, out string wood)
        {
            wood = null;
            var code = stack?.Collectible?.Code;
            if (code == null) return false;
            string have = code.ToString(), kind = KindOf(item);
            if (kind == null) return have == item;
            int at = item.IndexOf("-" + kind, StringComparison.Ordinal) + 1;
            string head = item[..at], tail = item[(at + kind.Length)..];
            if (have.Length <= head.Length + tail.Length || !have.StartsWith(head) || !have.EndsWith(tail)) return false;
            wood = have[head.Length..^tail.Length];
            if (wood.Contains('-') || kind == "conifer" && !Conifers.Contains(wood)) return false;
            return !kinds.TryGetValue(kind, out string set) || set == wood;
        }

        /// <summary>The item itself, once the ship's woods are known; oak and pine before.</summary>
        public static string Code(string item, IReadOnlyDictionary<string, string> kinds)
        {
            string kind = KindOf(item);
            return kind == null ? item : item.Replace("-" + kind, "-" + kinds.GetValueOrDefault(kind, kind == "wood" ? "oak" : "pine"));
        }

        public static ItemStack Stack(IWorldAccessor world, string item, IReadOnlyDictionary<string, string> kinds, int size)
        {
            var at = new AssetLocation(Code(item, kinds));
            var thing = (CollectibleObject)world.GetItem(at) ?? world.GetBlock(at);
            return thing == null ? null : new ItemStack(thing, size);
        }

        /// <summary>What a player calls it: "oak planks" once the wood is set, "boards" before.</summary>
        public static string Name(IWorldAccessor world, string item, IReadOnlyDictionary<string, string> kinds)
        {
            string kind = KindOf(item);
            if (kind != null && !kinds.ContainsKey(kind)) return Lang.Get("ships:site-any-" + item.Split(':', '-')[1] + (kind == "conifer" ? "-conifer" : ""));
            return Stack(world, item, kinds, 1)?.GetName() ?? Lang.Get("ships:site-any-" + item.Split(':').Last());
        }
    }
}
